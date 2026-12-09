"""Schema and relationship tests for the Phase 1 data model."""

from datetime import timezone

import pytest
from sqlalchemy import delete, func, inspect, select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import selectinload

from app.models import (
    CurriculumNode,
    Drill,
    DrillItem,
    MistakeCard,
    ReviewLog,
    Tenant,
    User,
)
from app.models.enums import (
    CurriculumNodeType,
    DrillItemType,
    ErrorTag,
    MistakeSourceType,
    UserRole,
)

EXPECTED_TABLES = {
    "tenants",
    "users",
    "curriculum_nodes",
    "drills",
    "drill_items",
    "mistake_cards",
    "review_logs",
}


async def _make_tenant(session, slug: str = "tenant-a") -> Tenant:
    tenant = Tenant(slug=slug, name=f"Tenant {slug}")
    session.add(tenant)
    await session.flush()
    return tenant


async def _make_user(
    session,
    tenant: Tenant,
    *,
    bale_user_id: int | None = None,
    role: UserRole = UserRole.STUDENT,
) -> User:
    user = User(
        tenant_id=tenant.id,
        bale_user_id=bale_user_id,
        full_name="Sample User",
        role=role,
    )
    session.add(user)
    await session.flush()
    return user


async def test_all_tables_exist(db_session):
    table_names = await db_session.run_sync(
        lambda sync_session: set(inspect(sync_session.connection()).get_table_names())
    )
    assert EXPECTED_TABLES <= table_names


async def test_tenant_user_relationship_and_partial_index(db_session):
    tenant = await _make_tenant(db_session)
    user = await _make_user(db_session, tenant, bale_user_id=1001)

    loaded = await db_session.scalar(
        select(Tenant)
        .where(Tenant.id == tenant.id)
        .options(selectinload(Tenant.users))
    )
    assert loaded is not None
    assert [u.id for u in loaded.users] == [user.id]
    assert loaded.users[0].tenant.id == tenant.id

    indexes = await db_session.run_sync(
        lambda sync_session: inspect(sync_session.connection()).get_indexes("users")
    )
    unique_tenant_bale = [
        idx
        for idx in indexes
        if idx["unique"]
        and set(idx["column_names"]) == {"tenant_id", "bale_user_id"}
    ]
    assert len(unique_tenant_bale) == 1


async def test_null_bale_user_ids_are_not_constrained(db_session):
    tenant = await _make_tenant(db_session)
    await _make_user(db_session, tenant, bale_user_id=None)
    await _make_user(db_session, tenant, bale_user_id=None)
    count = await db_session.scalar(
        select(func.count()).select_from(User).where(User.tenant_id == tenant.id)
    )
    assert count == 2


async def test_bale_user_id_unique_per_tenant(db_session):
    tenant = await _make_tenant(db_session)
    await _make_user(db_session, tenant, bale_user_id=2002)

    with pytest.raises(IntegrityError):
        await _make_user(db_session, tenant, bale_user_id=2002)


async def test_same_bale_user_id_allowed_in_other_tenant(db_session):
    tenant_a = await _make_tenant(db_session, "tenant-a")
    tenant_b = await _make_tenant(db_session, "tenant-b")
    await _make_user(db_session, tenant_a, bale_user_id=3003)
    user_b = await _make_user(db_session, tenant_b, bale_user_id=3003)
    assert user_b.id is not None


async def test_curriculum_tree_and_cascade(db_session):
    major = CurriculumNode(
        node_type=CurriculumNodeType.MAJOR, title_fa="علوم تجربی", order_index=1
    )
    db_session.add(major)
    await db_session.flush()

    grade = CurriculumNode(
        parent_id=major.id,
        node_type=CurriculumNodeType.GRADE,
        title_fa="دوازدهم",
        order_index=12,
    )
    db_session.add(grade)
    await db_session.flush()

    subject = CurriculumNode(
        parent_id=grade.id,
        node_type=CurriculumNodeType.SUBJECT,
        title_fa="زیست‌شناسی",
        order_index=1,
    )
    db_session.add(subject)
    await db_session.flush()

    loaded = await db_session.scalar(
        select(CurriculumNode)
        .where(CurriculumNode.id == major.id)
        .options(selectinload(CurriculumNode.children))
    )
    assert loaded is not None
    assert [child.title_fa for child in loaded.children] == ["دوازدهم"]

    subtree_ids = [major.id, grade.id, subject.id]
    await db_session.execute(delete(CurriculumNode).where(CurriculumNode.id == major.id))
    await db_session.flush()
    remaining = await db_session.scalar(
        select(func.count())
        .select_from(CurriculumNode)
        .where(CurriculumNode.id.in_(subtree_ids))
    )
    assert remaining == 0


async def test_drill_items_cascade_on_drill_delete(db_session):
    tenant = await _make_tenant(db_session)
    author = await _make_user(db_session, tenant, role=UserRole.TEACHER)
    node = CurriculumNode(
        node_type=CurriculumNodeType.SUBJECT, title_fa="شیمی", order_index=2
    )
    db_session.add(node)
    await db_session.flush()

    drill = Drill(
        tenant_id=tenant.id,
        author_id=author.id,
        curriculum_node_id=node.id,
        title="Drill 1",
    )
    db_session.add(drill)
    await db_session.flush()

    db_session.add_all(
        [
            DrillItem(
                drill_id=drill.id,
                item_type=DrillItemType.MCQ,
                prompt_json={"text": "Q1", "latex": "x^2", "options": ["a", "b"]},
                solution_json={"answer": "a", "explanation": "..."},
                order_index=1,
            ),
            DrillItem(
                drill_id=drill.id,
                item_type=DrillItemType.TRUE_FALSE_TRAP,
                prompt_json={"text": "Q2"},
                solution_json={"answer": True},
                order_index=2,
            ),
        ]
    )
    await db_session.flush()
    assert await db_session.scalar(
        select(func.count()).select_from(DrillItem).where(DrillItem.drill_id == drill.id)
    ) == 2

    await db_session.execute(delete(Drill).where(Drill.id == drill.id))
    await db_session.flush()
    assert (
        await db_session.scalar(
            select(func.count())
            .select_from(DrillItem)
            .where(DrillItem.drill_id == drill.id)
        )
        == 0
    )


async def test_mistake_card_sm2_defaults_and_review_cascade(db_session):
    tenant = await _make_tenant(db_session)
    student = await _make_user(db_session, tenant)

    card = MistakeCard(
        tenant_id=tenant.id,
        student_id=student.id,
        source_type=MistakeSourceType.MANUAL_PHOTO,
        error_tag=ErrorTag.CARELESS,
        image_s3_key="mistakes/photo-1.jpg",
        question_text=None,
    )
    db_session.add(card)
    await db_session.flush()

    assert card.ease_factor == 2.5
    assert card.interval_days == 0
    assert card.repetitions == 0
    assert card.next_review_at is None
    assert card.created_at.tzinfo is not None
    assert card.created_at.utcoffset() == timezone.utc.utcoffset(None)

    db_session.add(
        ReviewLog(
            tenant_id=tenant.id,
            student_id=student.id,
            mistake_card_id=card.id,
            quality_rating=5,
        )
    )
    await db_session.flush()

    await db_session.execute(delete(MistakeCard).where(MistakeCard.id == card.id))
    await db_session.flush()
    assert (
        await db_session.scalar(
            select(func.count())
            .select_from(ReviewLog)
            .where(ReviewLog.mistake_card_id == card.id)
        )
        == 0
    )


async def test_review_log_quality_rating_range(db_session):
    tenant = await _make_tenant(db_session)
    student = await _make_user(db_session, tenant)
    card = MistakeCard(
        tenant_id=tenant.id,
        student_id=student.id,
        source_type=MistakeSourceType.DRILL_AUTO,
        error_tag=ErrorTag.CONCEPTUAL_GAP,
    )
    db_session.add(card)
    await db_session.flush()

    with pytest.raises(IntegrityError):
        db_session.add(
            ReviewLog(
                tenant_id=tenant.id,
                student_id=student.id,
                mistake_card_id=card.id,
                quality_rating=6,
            )
        )
        await db_session.flush()


async def test_enums_are_stored_as_lowercase_values(db_session):
    tenant = await _make_tenant(db_session)
    user = await _make_user(db_session, tenant, role=UserRole.TEACHER)
    node = CurriculumNode(
        node_type=CurriculumNodeType.CHAPTER,
        title_fa="فصل آزمایشی",
        order_index=3,
    )
    db_session.add(node)
    await db_session.flush()

    role = await db_session.scalar(
        text("SELECT role::text FROM users WHERE id = :uid"), {"uid": user.id}
    )
    node_type = await db_session.scalar(
        text("SELECT node_type::text FROM curriculum_nodes WHERE id = :nid"),
        {"nid": node.id},
    )
    assert role == "teacher"
    assert node_type == "chapter"
