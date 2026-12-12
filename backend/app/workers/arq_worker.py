"""ARQ worker for scheduled Bale notifications.

The daily cron job sends one reminder per student who has at least one due
Mistake Vault card. Redis ``SET NX EX`` keys make the job idempotent, so a
worker restart or a duplicate cron tick cannot spam a student. A single blocked
user (403, chat not found, ...) is logged and skipped without aborting the
tenant batch.
"""

from __future__ import annotations

import logging
from datetime import datetime
from uuid import UUID

import httpx
from arq import cron
from arq.connections import RedisSettings
from redis.asyncio import Redis
from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.database import AsyncSessionLocal
from app.core.security import (
    SecurityConfigError,
    TokenDecryptionError,
    decrypt_bot_token,
)
from app.models import MistakeCard, Tenant, User
from app.models.base import utcnow
from app.models.enums import UserRole
from app.services.bale_client import BaleAPIError, BaleClient

logger = logging.getLogger(__name__)

REMINDER_TEXT = "شما {due_count} کارت آماده مرور در دفتر خطا دارید."
REMINDER_BUTTON_TEXT = "شروع مرور"
REMINDER_IDEMPOTENCY_TTL_SECONDS = 72_000


def _redis_settings() -> RedisSettings:
    return RedisSettings.from_dsn(settings.arq_redis_url)


def _today() -> str:
    return utcnow().date().isoformat()


def _review_url(tenant: Tenant) -> str:
    return (
        f"{settings.mini_app_base_url.rstrip('/')}/review?tenant={tenant.slug}"
    )


def _reminder_markup(tenant: Tenant) -> dict:
    return {
        "inline_keyboard": [
            [
                {
                    "text": REMINDER_BUTTON_TEXT,
                    "web_app": {"url": _review_url(tenant)},
                }
            ]
        ]
    }


async def _due_recipients(
    db: AsyncSession, tenant_id: UUID, now: datetime
) -> list[tuple[UUID, int, int]]:
    """Return ``(user_id, bale_user_id, due_count)`` for students with due work."""
    rows = await db.execute(
        select(
            User.id,
            User.bale_user_id,
            func.count(MistakeCard.id),
        )
        .join(MistakeCard, MistakeCard.student_id == User.id)
        .where(
            User.tenant_id == tenant_id,
            User.role == UserRole.STUDENT,
            User.bale_user_id.is_not(None),
            MistakeCard.tenant_id == tenant_id,
            or_(
                MistakeCard.next_review_at.is_(None),
                MistakeCard.next_review_at <= now,
            ),
        )
        .group_by(User.id, User.bale_user_id)
        .order_by(User.id)
    )
    return [
        (user_id, bale_user_id, due_count)
        for user_id, bale_user_id, due_count in rows.all()
        if bale_user_id is not None
    ]


async def send_daily_due_reminders(
    ctx: dict,
    db: AsyncSession | None = None,
) -> dict[str, int]:
    """Send due-card reminders to every tenant's students.

    ``db`` is an optional injection point used by the test suite; ARQ always
    calls the task with only ``ctx`` and the task opens its own session.
    """
    summary = {"sent": 0, "skipped": 0, "failed": 0}

    redis: Redis | None = ctx.get("redis")
    owns_redis = redis is None
    if redis is None:
        redis = Redis.from_url(settings.arq_redis_url, decode_responses=True)

    own_db = db is None
    session = db or AsyncSessionLocal()
    today = _today()
    now = utcnow()

    try:
        tenants = list(
            (
                await session.scalars(
                    select(Tenant).where(
                        Tenant.is_active.is_(True),
                        Tenant.bale_bot_token_encrypted.is_not(None),
                    )
                )
            ).all()
        )

        for tenant in tenants:
            try:
                bot_token = decrypt_bot_token(tenant.bale_bot_token_encrypted or "")
            except (TokenDecryptionError, SecurityConfigError):
                logger.exception(
                    "cannot decrypt bot token for tenant %s; skipping reminders",
                    tenant.slug,
                )
                continue

            recipients = await _due_recipients(session, tenant.id, now)
            if not recipients:
                continue

            client = BaleClient(bot_token)
            reply_markup = _reminder_markup(tenant)

            for user_id, bale_user_id, due_count in recipients:
                key = f"reminder:sent:{tenant.id}:{user_id}:{today}"
                claimed = await redis.set(
                    key,
                    "1",
                    nx=True,
                    ex=REMINDER_IDEMPOTENCY_TTL_SECONDS,
                )
                if not claimed:
                    summary["skipped"] += 1
                    continue

                try:
                    await client.send_message(
                        chat_id=bale_user_id,
                        text=REMINDER_TEXT.format(due_count=due_count),
                        reply_markup=reply_markup,
                    )
                except (BaleAPIError, httpx.HTTPError):
                    logger.exception(
                        "failed to send due reminder to user %s in tenant %s",
                        user_id,
                        tenant.slug,
                    )
                    summary["failed"] += 1
                    continue

                summary["sent"] += 1
    finally:
        if own_db:
            await session.close()
        if owns_redis:
            await redis.aclose()

    logger.info("daily due reminders: %s", summary)
    return summary


class WorkerSettings:
    """``arq app.workers.arq_worker.WorkerSettings`` entrypoint."""

    functions = [send_daily_due_reminders]
    cron_jobs = [
        # Daily at 06:00 UTC: a calm morning nudge before the school day.
        cron(send_daily_due_reminders, hour=6, minute=0),
    ]
    redis_settings = _redis_settings()
