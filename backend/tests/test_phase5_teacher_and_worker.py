"""Phase 5 tests: webhook dedup, teacher analytics and the ARQ reminder job."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from uuid import uuid4

import pytest
import pytest_asyncio
from cryptography.fernet import Fernet
from httpx import ASGITransport, AsyncClient
from redis.asyncio import Redis
from sqlalchemy import func, select

from app.core.config import settings
from app.core.database import get_db
from app.core.security import create_access_token, encrypt_bot_token
from app.main import app
from app.models import CurriculumNode, Drill, MistakeCard, Tenant, User
from app.models.base import utcnow
from app.models.enums import (
    CurriculumNodeType,
    ErrorTag,
    DrillItemType,
    MistakeSourceType,
    UserRole,
)
from app.workers.arq_worker import send_daily_due_reminders

NOW = datetime(2026, 12, 12, 9, 0, tzinfo=timezone.utc)


# ---------------------------------------------------------------------------
# Fixtures and helpers
# ---------------------------------------------------------------------------


@pytest.fixture
def fernet_key(monkeypatch):
    key = Fernet.generate_key().decode()
    monkeypatch.setattr(settings, "token_encryption_key", key)
    return key


@pytest_asyncio.fixture
async def api_client(db_session):
    async def _override_get_db():
        yield db_session

    app.dependency_overrides[get_db] = _override_get_db
    async with AsyncClient(
        transport=ASGITransport(app=app), base_url="http://test"
    ) as client:
        yield client
    app.dependency_overrides.clear()


def auth_headers(user: User) -> dict[str, str]:
    token = create_access_token(user.id, user.tenant_id, user.role.value)
    return {"Authorization": f"Bearer {token}"}


async def make_tenant(
    db_session,
    *,
    slug: str | None = None,
    bot_token: str | None = None,
) -> Tenant:
    tenant = Tenant(
        slug=slug or f"p5-{uuid4().hex[:8]}",
        name="Phase 5 Tenant",
        bale_bot_token_encrypted=(
            encrypt_bot_token(bot_token) if bot_token is not None else None
        ),
        bale_bot_username="phase5_bot",
    )
    db_session.add(tenant)
    await db_session.flush()
    return tenant


async def make_user(
    db_session,
    tenant: Tenant,
    *,
    role: UserRole = UserRole.STUDENT,
    bale_user_id: int | None = None,
    name: str = "Phase 5 User",
) -> User:
    user = User(
        tenant_id=tenant.id,
        full_name=name,
        role=role,
        bale_user_id=bale_user_id,
    )
    db_session.add(user)
    await db_session.flush()
    return user


async def make_node(db_session, title: str) -> CurriculumNode:
    node = CurriculumNode(
        parent_id=None,
        node_type=CurriculumNodeType.SUBTOPIC,
        title_fa=title,
        order_index=0,
    )
    db_session.add(node)
    await db_session.flush()
    return node


async def make_card(
    db_session,
    *,
    tenant: Tenant,
    student: User,
    node: CurriculumNode,
    error_tag: ErrorTag,
    ease_factor: float,
    next_review_at: datetime | None,
) -> MistakeCard:
    card = MistakeCard(
        tenant_id=tenant.id,
        student_id=student.id,
        curriculum_node_id=node.id,
        source_type=MistakeSourceType.MANUAL_PHOTO,
        error_tag=error_tag,
        ease_factor=ease_factor,
        interval_days=0,
        repetitions=0,
        next_review_at=next_review_at,
    )
    db_session.add(card)
    await db_session.flush()
    return card


def _start_update(update_id: int, bale_user_id: int = 777001) -> dict:
    return {
        "update_id": update_id,
        "message": {
            "message_id": 10,
            "date": 1_700_000_000,
            "from": {
                "id": bale_user_id,
                "first_name": "سارا",
                "last_name": "احمدی",
                "username": "sara_p5",
            },
            "chat": {"id": bale_user_id, "type": "private"},
            "text": "/start",
        },
    }


# ---------------------------------------------------------------------------
# Webhook update_id deduplication
# ---------------------------------------------------------------------------


async def test_webhook_duplicate_update_id_is_ignored(
    api_client, db_session, fernet_key, monkeypatch
):
    tenant = await make_tenant(db_session, bot_token="123456:phase5-bot")
    sent: list[dict] = []

    async def fake_send_message(self, chat_id, text, reply_markup=None):
        sent.append(
            {"chat_id": chat_id, "text": text, "reply_markup": reply_markup}
        )
        return {"ok": True, "result": {"message_id": 1}}

    monkeypatch.setattr(
        "app.api.webhooks.BaleClient.send_message", fake_send_message
    )

    redis = Redis.from_url(settings.redis_url, decode_responses=True)
    key = f"webhook:bale:{tenant.id}:9001"
    try:
        await redis.delete(key)

        first = await api_client.post(
            f"/webhooks/bale/{tenant.id}", json=_start_update(9001)
        )
        second = await api_client.post(
            f"/webhooks/bale/{tenant.id}", json=_start_update(9001)
        )

        assert first.status_code == 200
        assert first.json() == {"ok": True}
        assert second.status_code == 200
        assert second.json() == {"ok": True, "duplicate": True}

        # The duplicate must not re-send the welcome or create a second user.
        assert len(sent) == 1
        user_count = await db_session.scalar(
            select(func.count())
            .select_from(User)
            .where(
                User.tenant_id == tenant.id,
                User.bale_user_id == 777001,
            )
        )
        assert user_count == 1
    finally:
        await redis.delete(key)
        await redis.aclose()


# ---------------------------------------------------------------------------
# Teacher drill management
# ---------------------------------------------------------------------------


async def _create_drill(
    client: AsyncClient,
    teacher: User,
    node: CurriculumNode,
    *,
    title: str = "تمرین فاز پنج",
    published: bool = False,
) -> dict:
    response = await client.post(
        "/api/v1/drills",
        json={
            "title": title,
            "curriculum_node_id": str(node.id),
            "is_published": published,
            "items": [
                {
                    "item_type": DrillItemType.MCQ.value,
                    "prompt_json": {"text": "۲+۲؟", "options": []},
                    "solution_json": {"correct_option": "A"},
                    "order_index": 0,
                },
                {
                    "item_type": DrillItemType.TRUE_FALSE_TRAP.value,
                    "prompt_json": {"text": "زمین گرد است."},
                    "solution_json": {"is_true": True},
                    "order_index": 1,
                },
            ],
        },
        headers=auth_headers(teacher),
    )
    assert response.status_code == 201, response.text
    return response.json()


async def test_managed_drills_include_drafts_and_item_counts(
    api_client, db_session
):
    tenant = await make_tenant(db_session)
    teacher = await make_user(db_session, tenant, role=UserRole.TEACHER)
    student = await make_user(db_session, tenant)
    node = await make_node(db_session, "ریاضی")
    drill = await _create_drill(api_client, teacher, node)

    response = await api_client.get(
        "/api/v1/drills/manage", headers=auth_headers(teacher)
    )

    assert response.status_code == 200, response.text
    rows = response.json()
    assert len(rows) == 1
    assert rows[0]["id"] == drill["id"]
    assert rows[0]["item_count"] == 2
    assert rows[0]["is_published"] is False
    assert rows[0]["curriculum_node_id"] == str(node.id)

    denied = await api_client.get(
        "/api/v1/drills/manage", headers=auth_headers(student)
    )
    assert denied.status_code == 403


async def test_delete_drill_item_is_tenant_scoped(api_client, db_session):
    tenant = await make_tenant(db_session)
    teacher = await make_user(db_session, tenant, role=UserRole.TEACHER)
    other_tenant = await make_tenant(db_session)
    other_teacher = await make_user(
        db_session, other_tenant, role=UserRole.TEACHER
    )
    node = await make_node(db_session, "فیزیک")
    drill = await _create_drill(api_client, teacher, node)
    item_id = drill["items"][0]["id"]

    forbidden = await api_client.delete(
        f"/api/v1/drills/{drill['id']}/items/{item_id}",
        headers=auth_headers(other_teacher),
    )
    assert forbidden.status_code == 404

    deleted = await api_client.delete(
        f"/api/v1/drills/{drill['id']}/items/{item_id}",
        headers=auth_headers(teacher),
    )
    assert deleted.status_code == 204

    gone = await api_client.delete(
        f"/api/v1/drills/{drill['id']}/items/{item_id}",
        headers=auth_headers(teacher),
    )
    assert gone.status_code == 404


# ---------------------------------------------------------------------------
# Cohort weakness analytics
# ---------------------------------------------------------------------------


async def test_cohort_weakness_aggregates_tenant_data(
    api_client, db_session
):
    tenant = await make_tenant(db_session)
    teacher = await make_user(db_session, tenant, role=UserRole.TEACHER)
    student_a = await make_user(db_session, tenant, name="دانش‌آموز الف")
    student_b = await make_user(db_session, tenant, name="دانش‌آموز ب")

    math_node = await make_node(db_session, "ریاضی")
    physics_node = await make_node(db_session, "فیزیک")

    await make_card(
        db_session,
        tenant=tenant,
        student=student_a,
        node=math_node,
        error_tag=ErrorTag.CONCEPTUAL_GAP,
        ease_factor=2.5,
        next_review_at=None,
    )
    await make_card(
        db_session,
        tenant=tenant,
        student=student_b,
        node=math_node,
        error_tag=ErrorTag.CONCEPTUAL_GAP,
        ease_factor=2.0,
        next_review_at=NOW - timedelta(days=1),
    )
    await make_card(
        db_session,
        tenant=tenant,
        student=student_a,
        node=physics_node,
        error_tag=ErrorTag.CARELESS,
        ease_factor=3.0,
        next_review_at=NOW + timedelta(days=10),
    )

    # A second tenant's cards must never leak into the first teacher's report.
    other_tenant = await make_tenant(db_session)
    other_teacher = await make_user(
        db_session, other_tenant, role=UserRole.TEACHER
    )
    other_student = await make_user(db_session, other_tenant)
    chemistry_node = await make_node(db_session, "شیمی")
    await make_card(
        db_session,
        tenant=other_tenant,
        student=other_student,
        node=chemistry_node,
        error_tag=ErrorTag.FORMULA_SLIP,
        ease_factor=1.5,
        next_review_at=None,
    )

    response = await api_client.get(
        "/api/v1/analytics/cohort-weakness", headers=auth_headers(teacher)
    )
    assert response.status_code == 200, response.text
    rows = response.json()

    assert [row["title_fa"] for row in rows] == ["ریاضی", "فیزیک"]
    math_row, physics_row = rows

    assert math_row["total_mistakes"] == 2
    assert math_row["due_mistakes"] == 2
    assert math_row["affected_students"] == 2
    assert math_row["avg_ease_factor"] == pytest.approx(2.25)
    assert math_row["error_tag_breakdown"] == {"conceptual_gap": 2}

    assert physics_row["total_mistakes"] == 1
    assert physics_row["due_mistakes"] == 0
    assert physics_row["affected_students"] == 1
    assert physics_row["avg_ease_factor"] == pytest.approx(3.0)
    assert physics_row["error_tag_breakdown"] == {"careless": 1}

    other_response = await api_client.get(
        "/api/v1/analytics/cohort-weakness",
        headers=auth_headers(other_teacher),
    )
    assert other_response.status_code == 200
    other_rows = other_response.json()
    assert len(other_rows) == 1
    assert other_rows[0]["title_fa"] == "شیمی"
    assert other_rows[0]["total_mistakes"] == 1

    student_response = await api_client.get(
        "/api/v1/analytics/cohort-weakness", headers=auth_headers(student_a)
    )
    assert student_response.status_code == 403


# ---------------------------------------------------------------------------
# ARQ daily reminder job
# ---------------------------------------------------------------------------


async def test_send_daily_due_reminders_is_idempotent(
    db_session, fernet_key, monkeypatch
):
    tenant = await make_tenant(
        db_session,
        slug=f"p5-reminders-{uuid4().hex[:6]}",
        bot_token="123456:phase5-reminder-bot",
    )
    student_due = await make_user(
        db_session, tenant, bale_user_id=880001, name="دانش‌آموز بدهکار"
    )
    student_future = await make_user(
        db_session, tenant, bale_user_id=880002, name="دانش‌آموز آینده"
    )
    student_empty = await make_user(
        db_session, tenant, bale_user_id=880003, name="دانش‌آموز بی‌کارت"
    )
    node = await make_node(db_session, "زیست")

    await make_card(
        db_session,
        tenant=tenant,
        student=student_due,
        node=node,
        error_tag=ErrorTag.TIME_PRESSURE,
        ease_factor=2.5,
        next_review_at=None,
    )
    await make_card(
        db_session,
        tenant=tenant,
        student=student_future,
        node=node,
        error_tag=ErrorTag.TRAP_WORDING,
        ease_factor=2.5,
        next_review_at=utcnow() + timedelta(days=5),
    )
    # student_empty intentionally has no cards.

    calls: list[dict] = []

    async def fake_send_message(self, chat_id, text, reply_markup=None):
        calls.append(
            {"chat_id": chat_id, "text": text, "reply_markup": reply_markup}
        )
        return {"ok": True, "result": {"message_id": 1}}

    monkeypatch.setattr(
        "app.workers.arq_worker.BaleClient.send_message", fake_send_message
    )

    redis = Redis.from_url(settings.arq_redis_url, decode_responses=True)
    today = utcnow().date().isoformat()
    keys = [
        f"reminder:sent:{tenant.id}:{student.id}:{today}"
        for student in (student_due, student_future, student_empty)
    ]
    try:
        for key in keys:
            await redis.delete(key)

        first = await send_daily_due_reminders({"redis": redis}, db=db_session)

        assert first == {"sent": 1, "skipped": 0, "failed": 0}
        assert len(calls) == 1
        call = calls[0]
        assert call["chat_id"] == 880001
        assert "1" in call["text"]
        assert "دفتر خطا" in call["text"]
        button = call["reply_markup"]["inline_keyboard"][0][0]
        assert button["web_app"]["url"].endswith(
            f"/review?tenant={tenant.slug}"
        )

        # A second run the same day is fully idempotent.
        second = await send_daily_due_reminders({"redis": redis}, db=db_session)
        assert second == {"sent": 0, "skipped": 1, "failed": 0}
        assert len(calls) == 1
    finally:
        for key in keys:
            await redis.delete(key)
        await redis.aclose()
