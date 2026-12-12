"""Inbound Bale Bot API webhooks, one URL per tenant."""

from __future__ import annotations

import hmac
import logging
from uuid import UUID

import httpx
from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from redis.asyncio import Redis
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.database import get_db
from app.core.redis import get_redis
from app.core.security import (
    SecurityConfigError,
    TokenDecryptionError,
    decrypt_bot_token,
)
from app.models import Tenant, User
from app.models.enums import UserRole
from app.services.bale_client import BaleAPIError, BaleClient

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/webhooks", tags=["webhooks"])

SECRET_HEADER = "X-Bale-Bot-Api-Secret-Token"
WELCOME_TEXT = "سلام {name}! به پلتفرم کنکور خوش آمدید. برای شروع تمرین، دکمه زیر را بزنید."
WEBHOOK_DEDUP_TTL_SECONDS = 86_400


async def _claim_update(redis: Redis, tenant_id: UUID, update_id: int) -> bool:
    """Return ``True`` the first time an update is seen, ``False`` afterwards.

    Bale (like Telegram) redelivers an update when a webhook is slow or returns
    a non-2xx response. ``SET NX`` gives an atomic 24-hour idempotency window so
    the same ``update_id`` cannot create users or send messages twice.
    """
    key = f"webhook:bale:{tenant_id}:{update_id}"
    claimed = await redis.set(key, "1", nx=True, ex=WEBHOOK_DEDUP_TTL_SECONDS)
    return bool(claimed)


def _is_start_command(message: dict) -> bool:
    text = message.get("text")
    if not isinstance(text, str):
        return False
    parts = text.strip().split(maxsplit=1)
    if not parts:
        return False
    command = parts[0].split("@", 1)[0].lower()
    return command == "/start"


def _full_name(sender: dict) -> str:
    parts = [sender.get("first_name"), sender.get("last_name")]
    name = " ".join(part.strip() for part in parts if isinstance(part, str) and part.strip())
    if name:
        return name[:255]
    username = sender.get("username")
    if isinstance(username, str) and username:
        return username[:255]
    return f"Bale user {sender['id']}"


async def _upsert_user(db: AsyncSession, tenant_id: UUID, sender: dict) -> User:
    user = await db.scalar(
        select(User).where(
            User.tenant_id == tenant_id,
            User.bale_user_id == sender["id"],
        )
    )
    full_name = _full_name(sender)
    if user is None:
        user = User(
            tenant_id=tenant_id,
            bale_user_id=sender["id"],
            full_name=full_name,
            role=UserRole.STUDENT,
        )
        db.add(user)
    elif user.full_name != full_name:
        user.full_name = full_name
    await db.commit()
    await db.refresh(user)
    return user


async def _send_welcome(tenant: Tenant, chat_id: int, name: str) -> None:
    if not tenant.bale_bot_token_encrypted:
        logger.warning("tenant %s has no bot token; skipping welcome", tenant.slug)
        return

    try:
        bot_token = decrypt_bot_token(tenant.bale_bot_token_encrypted)
    except (TokenDecryptionError, SecurityConfigError):
        logger.exception("cannot decrypt bot token for tenant %s", tenant.slug)
        return

    mini_app_url = f"{settings.mini_app_base_url.rstrip('/')}/?tenant={tenant.slug}"
    reply_markup = {
        "inline_keyboard": [
            [
                {
                    "text": "شروع تمرین",
                    "web_app": {"url": mini_app_url},
                }
            ]
        ]
    }

    try:
        client = BaleClient(bot_token)
        await client.send_message(
            chat_id=chat_id,
            text=WELCOME_TEXT.format(name=name),
            reply_markup=reply_markup,
        )
    except (BaleAPIError, httpx.HTTPError):
        # The update is still acknowledged: Bale would otherwise retry a
        # message we could not deliver, forever.
        logger.exception("failed to send welcome message to chat %s", chat_id)


@router.post("/bale/{tenant_id}")
async def bale_webhook(
    tenant_id: UUID,
    request: Request,
    secret: str | None = Query(default=None),
    db: AsyncSession = Depends(get_db),
    redis: Redis = Depends(get_redis),
) -> dict:
    """Receive a Bale update for one tenant.

    Returns ``{"ok": true}`` for every update that is handled or intentionally
    ignored, so Bale does not redeliver it. A repeated ``update_id`` is
    acknowledged with ``{"ok": true, "duplicate": true}`` and is not
    re-processed.
    """
    tenant = await db.get(Tenant, tenant_id)
    if tenant is None or not tenant.is_active:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Tenant not found or inactive",
        )

    if tenant.bale_webhook_secret:
        provided = request.headers.get(SECRET_HEADER) or secret
        if not provided or not hmac.compare_digest(
            provided, tenant.bale_webhook_secret
        ):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Invalid webhook secret",
            )

    try:
        update = await request.json()
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Body must be a JSON object",
        ) from exc
    if not isinstance(update, dict):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Body must be a JSON object",
        )

    update_id = update.get("update_id")
    # ``bool`` is a subclass of ``int``; only real integer ids are deduplicated.
    if isinstance(update_id, int) and not isinstance(update_id, bool):
        if not await _claim_update(redis, tenant.id, update_id):
            logger.info(
                "ignoring duplicate Bale update %s for tenant %s",
                update_id,
                tenant.slug,
            )
            return {"ok": True, "duplicate": True}

    message = update.get("message")
    if not isinstance(message, dict) or not _is_start_command(message):
        return {"ok": True}

    sender = message.get("from")
    if not isinstance(sender, dict) or not isinstance(sender.get("id"), int):
        logger.warning("ignoring /start without a usable sender in %s", tenant.slug)
        return {"ok": True}

    user = await _upsert_user(db, tenant.id, sender)
    await _send_welcome(tenant, chat_id=sender["id"], name=user.full_name)
    return {"ok": True}
