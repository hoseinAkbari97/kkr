"""Phase 3 tests: SM-2, pre-signed media, Mistake Vault and drills."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from uuid import UUID, uuid4

import httpx
import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from sqlalchemy import func, select

from app.core.config import settings
from app.core.database import get_db
from app.core.security import create_access_token
from app.main import app
from app.models import CurriculumNode, MistakeCard, ReviewLog, Tenant, User
from app.models.enums import (
    CurriculumNodeType,
    DrillItemType,
    ErrorTag,
    MistakeSourceType,
    UserRole,
)
from app.services.srs import calculate_sm2
from app.services.storage import generate_presigned_download, get_s3_client

NOW = datetime(2026, 12, 9, 12, 0, tzinfo=timezone.utc)


# ---------------------------------------------------------------------------
# Fixtures and helpers
# ---------------------------------------------------------------------------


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


async def make_tenant_user(
    db_session,
    *,
    role: UserRole = UserRole.STUDENT,
    tenant: Tenant | None = None,
    name: str = "Test User",
) -> tuple[Tenant, User]:
    if tenant is None:
        tenant = Tenant(slug=f"t3-{uuid4().hex[:8]}", name="Tenant 3")
        db_session.add(tenant)
        await db_session.flush()

    user = User(tenant_id=tenant.id, full_name=name, role=role)
    db_session.add(user)
    await db_session.flush()
    return tenant, user


async def make_node(
    db_session,
    *,
    parent: CurriculumNode | None = None,
    title: str = "فصل آزمایشی",
) -> CurriculumNode:
    node = CurriculumNode(
        parent_id=parent.id if parent else None,
        node_type=CurriculumNodeType.SUBTOPIC,
        title_fa=title,
        order_index=0,
    )
    db_session.add(node)
    await db_session.flush()
    return node


def mcq_item(
    *,
    correct_option: str = "A",
    order_index: int = 0,
) -> dict:
    return {
        "item_type": DrillItemType.MCQ.value,
        "prompt_json": {"text": "کدام گزینه درست است؟"},
        "solution_json": {"correct_option": correct_option, "explanation": "چون..."},
        "order_index": order_index,
    }


async def create_drill(
    client: AsyncClient,
    teacher: User,
    node: CurriculumNode,
    *,
    published: bool = True,
    items: list[dict] | None = None,
) -> dict:
    response = await client.post(
        "/api/v1/drills",
        json={
            "title": "تمرین آزمایشی",
            "curriculum_node_id": str(node.id),
            "is_published": published,
            "items": items if items is not None else [mcq_item()],
        },
        headers=auth_headers(teacher),
    )
    assert response.status_code == 201, response.text
    return response.json()


# ---------------------------------------------------------------------------
# SM-2 unit tests
# ---------------------------------------------------------------------------


def test_sm2_first_success_is_one_day():
    result = calculate_sm2(2.5, 0, 0, 4, NOW)

    assert result.repetitions == 1
    assert result.interval_days == 1
    assert result.ease_factor == pytest.approx(2.5)
    assert result.next_review_at == NOW + timedelta(days=1)


def test_sm2_second_success_is_six_days():
    result = calculate_sm2(2.5, 1, 1, 5, NOW)

    assert result.repetitions == 2
    assert result.interval_days == 6
    assert result.ease_factor == pytest.approx(2.6)


def test_sm2_later_success_multiplies_interval_by_ease():
    result = calculate_sm2(2.5, 6, 2, 4, NOW)

    assert result.repetitions == 3
    assert result.interval_days == round(6 * 2.5) == 15
    assert result.ease_factor == pytest.approx(2.5)
    assert result.next_review_at == NOW + timedelta(days=15)


def test_sm2_lapse_resets_progress():
    result = calculate_sm2(2.5, 15, 3, 2, NOW)

    assert result.repetitions == 0
    assert result.interval_days == 1
    assert result.ease_factor == pytest.approx(2.18)
    assert result.next_review_at == NOW + timedelta(days=1)


def test_sm2_ease_never_drops_below_floor():
    result = calculate_sm2(1.3, 6, 4, 0, NOW)

    assert result.ease_factor == pytest.approx(1.3)
    assert result.interval_days == 1
    assert result.repetitions == 0


@pytest.mark.parametrize("quality", [-1, 6, 99])
def test_sm2_rejects_out_of_range_quality(quality):
    with pytest.raises(ValueError):
        calculate_sm2(2.5, 0, 0, quality, NOW)


def test_sm2_is_deterministic_for_every_rating():
    for quality in range(6):
        first = calculate_sm2(2.2, 8, 2, quality, NOW)
        second = calculate_sm2(2.2, 8, 2, quality, NOW)
        assert first == second
        assert first.next_review_at == NOW + timedelta(days=first.interval_days)


# ---------------------------------------------------------------------------
# Media pre-signing
# ---------------------------------------------------------------------------


async def test_presigned_upload_and_download_round_trip(api_client, db_session):
    tenant, student = await make_tenant_user(db_session)
    payload = b"\x89PNG\r\n\x1a\nphase3-test-bytes"

    response = await api_client.post(
        "/api/v1/media/presign-upload",
        json={"purpose": "mistake_photo", "content_type": "image/png"},
        headers=auth_headers(student),
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["headers"] == {"Content-Type": "image/png"}
    assert body["expires_in"] == 300
    assert body["s3_key"].startswith(
        f"tenants/{tenant.id}/users/{student.id}/mistakes/"
    )
    assert body["s3_key"].endswith(".png")

    key = body["s3_key"]
    try:
        async with httpx.AsyncClient(timeout=10) as client:
            upload = await client.put(
                body["upload_url"],
                content=payload,
                headers={"Content-Type": "image/png"},
            )
            assert upload.status_code == 200, upload.text

            download = await client.get(generate_presigned_download(key))
            assert download.status_code == 200
            assert download.content == payload
    finally:
        get_s3_client().delete_object(Bucket=settings.s3_bucket_name, Key=key)


async def test_students_cannot_request_drill_asset_uploads(
    api_client, db_session
):
    _, student = await make_tenant_user(db_session)
    _, teacher = await make_tenant_user(db_session, role=UserRole.TEACHER)

    denied = await api_client.post(
        "/api/v1/media/presign-upload",
        json={"purpose": "drill_asset", "content_type": "image/webp"},
        headers=auth_headers(student),
    )
    allowed = await api_client.post(
        "/api/v1/media/presign-upload",
        json={"purpose": "drill_asset", "content_type": "image/webp"},
        headers=auth_headers(teacher),
    )

    assert denied.status_code == 403
    assert allowed.status_code == 200
    assert allowed.json()["s3_key"].startswith(
        f"tenants/{teacher.tenant_id}/drills/"
    )


# ---------------------------------------------------------------------------
# Curriculum
# ---------------------------------------------------------------------------


async def test_curriculum_nodes_and_tree(api_client, db_session):
    _, student = await make_tenant_user(db_session)
    root = await make_node(db_session, title="ریشه آزمایشی")
    child = await make_node(db_session, parent=root, title="زیرشاخه آزمایشی")

    roots = await api_client.get(
        "/api/v1/curriculum/nodes", headers=auth_headers(student)
    )
    children = await api_client.get(
        f"/api/v1/curriculum/nodes?parent_id={child.parent_id}",
        headers=auth_headers(student),
    )
    tree = await api_client.get(
        "/api/v1/curriculum/tree", headers=auth_headers(student)
    )

    assert roots.status_code == 200
    assert any(node["id"] == str(root.id) for node in roots.json())
    assert [node["id"] for node in children.json()] == [str(child.id)]
    assert tree.status_code == 200
    matched = [node for node in tree.json() if node["id"] == str(root.id)]
    assert matched and matched[0]["children"][0]["id"] == str(child.id)


# ---------------------------------------------------------------------------
# Tenant / role isolation
# ---------------------------------------------------------------------------


async def test_drills_are_isolated_between_tenants(api_client, db_session):
    tenant_a, teacher_a = await make_tenant_user(
        db_session, role=UserRole.TEACHER
    )
    _, student_a = await make_tenant_user(db_session, tenant=tenant_a)
    _, student_b = await make_tenant_user(db_session)

    node = await make_node(db_session)
    drill = await create_drill(api_client, teacher_a, node)

    listed_b = await api_client.get(
        "/api/v1/drills", headers=auth_headers(student_b)
    )
    fetched_b = await api_client.get(
        f"/api/v1/drills/{drill['id']}", headers=auth_headers(student_b)
    )
    submitted_b = await api_client.post(
        f"/api/v1/drills/{drill['id']}/items/{drill['items'][0]['id']}/submit",
        json={"answer": "A"},
        headers=auth_headers(student_b),
    )

    assert listed_b.status_code == 200
    assert listed_b.json() == []
    assert fetched_b.status_code == 404
    assert submitted_b.status_code == 404

    visible_a = await api_client.get(
        "/api/v1/drills", headers=auth_headers(student_a)
    )
    assert [item["id"] for item in visible_a.json()] == [drill["id"]]


async def test_mistake_cards_are_isolated_between_students(api_client, db_session):
    tenant_a, student_a = await make_tenant_user(db_session)
    _, student_b = await make_tenant_user(db_session, tenant=tenant_a)
    _, outsider = await make_tenant_user(db_session)

    created = await api_client.post(
        "/api/v1/mistakes",
        json={"error_tag": "careless", "question_text": "۱+۱ چند است؟"},
        headers=auth_headers(student_a),
    )
    assert created.status_code == 201, created.text
    card_id = created.json()["id"]

    other_list = await api_client.get(
        "/api/v1/mistakes", headers=auth_headers(student_b)
    )
    cross_tenant_list = await api_client.get(
        "/api/v1/mistakes", headers=auth_headers(outsider)
    )
    cross_tenant_review = await api_client.post(
        f"/api/v1/mistakes/{card_id}/review",
        json={"quality_rating": 5},
        headers=auth_headers(outsider),
    )
    cross_tenant_delete = await api_client.delete(
        f"/api/v1/mistakes/{card_id}", headers=auth_headers(outsider)
    )

    assert other_list.json()["total"] == 0
    assert cross_tenant_list.json()["total"] == 0
    assert cross_tenant_review.status_code == 404
    assert cross_tenant_delete.status_code == 404


async def test_students_cannot_use_teacher_endpoints(api_client, db_session):
    _, student = await make_tenant_user(db_session)
    node = await make_node(db_session)

    created = await api_client.post(
        "/api/v1/drills",
        json={
            "title": "غیرمجاز",
            "curriculum_node_id": str(node.id),
            "items": [],
        },
        headers=auth_headers(student),
    )

    assert created.status_code == 403


# ---------------------------------------------------------------------------
# Drill detail and submissions
# ---------------------------------------------------------------------------


async def test_drill_detail_never_leaks_solutions(api_client, db_session):
    _, teacher = await make_tenant_user(db_session, role=UserRole.TEACHER)
    _, student = await make_tenant_user(db_session, tenant=teacher.tenant)
    node = await make_node(db_session)
    drill = await create_drill(api_client, teacher, node)

    response = await api_client.get(
        f"/api/v1/drills/{drill['id']}", headers=auth_headers(student)
    )

    assert response.status_code == 200
    item = response.json()["items"][0]
    assert "solution_json" not in item
    assert "explanation" not in response.text


async def test_wrong_answer_auto_captures_and_resets_mistake(
    api_client, db_session
):
    _, teacher = await make_tenant_user(db_session, role=UserRole.TEACHER)
    _, student = await make_tenant_user(db_session, tenant=teacher.tenant)
    node = await make_node(db_session)
    drill = await create_drill(
        api_client, teacher, node, items=[mcq_item(correct_option="A")]
    )
    item_id = drill["items"][0]["id"]
    submit_url = f"/api/v1/drills/{drill['id']}/items/{item_id}/submit"

    first = await api_client.post(
        submit_url,
        json={"answer": "B", "error_tag": "formula_slip"},
        headers=auth_headers(student),
    )
    assert first.status_code == 200, first.text
    first_body = first.json()
    assert first_body["is_correct"] is False
    assert first_body["solution"]["correct_option"] == "A"
    card_id = first_body["mistake_card_id"]
    assert card_id is not None

    card = await db_session.get(MistakeCard, UUID(card_id))
    assert card.source_type is MistakeSourceType.DRILL_AUTO
    assert card.error_tag is ErrorTag.FORMULA_SLIP
    assert card.curriculum_node_id == node.id
    assert card.next_review_at is None

    # Review it once so there is state to reset.
    reviewed = await api_client.post(
        f"/api/v1/mistakes/{card_id}/review",
        json={"quality_rating": 5},
        headers=auth_headers(student),
    )
    assert reviewed.status_code == 200
    assert reviewed.json()["repetitions"] == 1
    assert reviewed.json()["interval_days"] == 1
    assert reviewed.json()["next_review_at"] is not None

    # A second wrong answer reuses the card and rewinds it, defaulting the tag.
    second = await api_client.post(
        submit_url, json={"answer": "C"}, headers=auth_headers(student)
    )
    assert second.status_code == 200
    assert second.json()["mistake_card_id"] == card_id

    await db_session.refresh(card)
    assert card.repetitions == 0
    assert card.interval_days == 0
    assert card.next_review_at is None
    assert card.error_tag is ErrorTag.CONCEPTUAL_GAP

    card_count = await db_session.scalar(
        select(func.count())
        .select_from(MistakeCard)
        .where(
            MistakeCard.tenant_id == student.tenant_id,
            MistakeCard.student_id == student.id,
            MistakeCard.source_drill_item_id == UUID(item_id),
        )
    )
    assert card_count == 1


async def test_correct_answer_creates_no_mistake_card(api_client, db_session):
    _, teacher = await make_tenant_user(db_session, role=UserRole.TEACHER)
    _, student = await make_tenant_user(db_session, tenant=teacher.tenant)
    node = await make_node(db_session)
    drill = await create_drill(api_client, teacher, node)
    item_id = drill["items"][0]["id"]

    response = await api_client.post(
        f"/api/v1/drills/{drill['id']}/items/{item_id}/submit",
        json={"answer": "A"},
        headers=auth_headers(student),
    )

    assert response.status_code == 200
    assert response.json()["is_correct"] is True
    assert response.json()["mistake_card_id"] is None
    count = await db_session.scalar(
        select(func.count())
        .select_from(MistakeCard)
        .where(MistakeCard.student_id == student.id)
    )
    assert count == 0


async def test_fill_blank_normalizes_persian_characters(api_client, db_session):
    _, teacher = await make_tenant_user(db_session, role=UserRole.TEACHER)
    _, student = await make_tenant_user(db_session, tenant=teacher.tenant)
    node = await make_node(db_session)
    drill = await create_drill(
        api_client,
        teacher,
        node,
        items=[
            {
                "item_type": DrillItemType.FILL_BLANK.value,
                "prompt_json": {"text": "دانش زیست‌شناسی چه نام دارد؟"},
                "solution_json": {"accepted_answers": ["زیست‌شناسی"]},
                "order_index": 0,
            }
        ],
    )
    item_id = drill["items"][0]["id"]

    response = await api_client.post(
        f"/api/v1/drills/{drill['id']}/items/{item_id}/submit",
        json={"answer": "  زيست‌شناسي  "},
        headers=auth_headers(student),
    )

    assert response.status_code == 200
    assert response.json()["is_correct"] is True


# ---------------------------------------------------------------------------
# Mistake Vault behaviour
# ---------------------------------------------------------------------------


async def test_manual_mistake_is_due_and_review_updates_state(
    api_client, db_session
):
    _, student = await make_tenant_user(db_session)
    created = await api_client.post(
        "/api/v1/mistakes",
        json={
            "error_tag": "trap_wording",
            "question_text": "سوال اشتباه",
            "user_notes": "دقت نکردم",
        },
        headers=auth_headers(student),
    )
    assert created.status_code == 201, created.text
    card_id = created.json()["id"]
    assert created.json()["source_type"] == "manual_photo"
    assert created.json()["next_review_at"] is None

    due = await api_client.get(
        "/api/v1/mistakes/due", headers=auth_headers(student)
    )
    assert due.status_code == 200
    assert any(item["id"] == card_id for item in due.json()["items"])

    reviewed = await api_client.post(
        f"/api/v1/mistakes/{card_id}/review",
        json={"quality_rating": 4},
        headers=auth_headers(student),
    )
    assert reviewed.status_code == 200
    body = reviewed.json()
    assert body["repetitions"] == 1
    assert body["interval_days"] == 1
    assert body["ease_factor"] == pytest.approx(2.5)

    logs = list(
        (
            await db_session.scalars(
                select(ReviewLog).where(ReviewLog.mistake_card_id == card_id)
            )
        ).all()
    )
    assert len(logs) == 1
    assert logs[0].quality_rating == 4

    # Scheduled for tomorrow, so it leaves the due queue.
    due_after = await api_client.get(
        "/api/v1/mistakes/due", headers=auth_headers(student)
    )
    assert all(item["id"] != card_id for item in due_after.json()["items"])

    deleted = await api_client.delete(
        f"/api/v1/mistakes/{card_id}", headers=auth_headers(student)
    )
    assert deleted.status_code == 204
    deleted_list = await api_client.get(
        "/api/v1/mistakes", headers=auth_headers(student)
    )
    assert deleted_list.json()["total"] == 0


async def test_mistake_list_includes_presigned_image_url(api_client, db_session):
    tenant, student = await make_tenant_user(db_session)
    key = f"tenants/{tenant.id}/users/{student.id}/mistakes/{uuid4().hex}.png"

    created = await api_client.post(
        "/api/v1/mistakes",
        json={"error_tag": "careless", "image_s3_key": key},
        headers=auth_headers(student),
    )
    assert created.status_code == 201, created.text

    listed = await api_client.get(
        "/api/v1/mistakes", headers=auth_headers(student)
    )
    item = listed.json()["items"][0]
    assert item["image_s3_key"] == key
    assert item["image_url"] is not None
    assert "X-Amz-Signature" in item["image_url"]


async def test_manual_mistake_rejects_foreign_image_key(api_client, db_session):
    tenant, student = await make_tenant_user(db_session)

    response = await api_client.post(
        "/api/v1/mistakes",
        json={
            "error_tag": "careless",
            "image_s3_key": f"tenants/{tenant.id}/users/{uuid4()}/mistakes/x.png",
        },
        headers=auth_headers(student),
    )

    assert response.status_code == 400
