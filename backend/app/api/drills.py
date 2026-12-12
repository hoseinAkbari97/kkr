"""Active-recall drills: teacher authoring and student submission.

Students never receive ``solution_json`` before submitting; grading happens on
the server against the stored solution. A wrong answer is auto-captured into
the student's Mistake Vault exactly once per drill item.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Response, status
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user, require_role
from app.core.database import get_db
from app.models import CurriculumNode, Drill, DrillItem, MistakeCard, User
from app.models.enums import DrillItemType, ErrorTag, MistakeSourceType, UserRole

router = APIRouter(prefix="/api/v1/drills", tags=["drills"])


class DrillItemCreate(BaseModel):
    item_type: DrillItemType
    prompt_json: dict[str, Any]
    solution_json: dict[str, Any]
    order_index: int = 0


class DrillCreate(BaseModel):
    title: str = Field(min_length=1, max_length=255)
    curriculum_node_id: UUID
    is_published: bool = False
    items: list[DrillItemCreate] = Field(default_factory=list)


class DrillUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=255)
    is_published: bool | None = None
    curriculum_node_id: UUID | None = None


class DrillOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    tenant_id: UUID
    author_id: UUID
    curriculum_node_id: UUID
    title: str
    is_published: bool
    created_at: datetime


class ManagedDrillOut(DrillOut):
    """Teacher-facing drill summary: includes drafts and the item count."""

    item_count: int


class DrillItemPublic(BaseModel):
    """Student-facing item: deliberately has no ``solution_json``."""

    id: UUID
    item_type: DrillItemType
    prompt_json: dict[str, Any]
    order_index: int


class DrillItemAuthored(DrillItemPublic):
    solution_json: dict[str, Any]


class DrillDetail(DrillOut):
    items: list[DrillItemPublic]


class DrillAuthoredDetail(DrillOut):
    items: list[DrillItemAuthored]


class SubmitRequest(BaseModel):
    answer: Any
    error_tag: ErrorTag | None = None


class SubmitResponse(BaseModel):
    is_correct: bool
    solution: dict[str, Any]
    mistake_card_id: UUID | None = None


def _persian_fold(value: str) -> str:
    """Strip and unify Arabic/Persian variants that look identical."""
    return value.strip().replace("ي", "ی").replace("ك", "ک")


def _is_correct(item: DrillItem, answer: Any) -> bool:
    solution = item.solution_json or {}

    if item.item_type is DrillItemType.MCQ:
        return "correct_option" in solution and answer == solution["correct_option"]
    if item.item_type is DrillItemType.TRUE_FALSE_TRAP:
        return "is_true" in solution and answer == solution["is_true"]
    if item.item_type is DrillItemType.FILL_BLANK:
        accepted = solution.get("accepted_answers")
        if not isinstance(answer, str) or not isinstance(accepted, list):
            return False
        normalized = _persian_fold(answer)
        return any(
            isinstance(candidate, str) and _persian_fold(candidate) == normalized
            for candidate in accepted
        )
    if item.item_type is DrillItemType.DIAGRAM_LABEL:
        labels = solution.get("labels")
        return isinstance(answer, dict) and isinstance(labels, dict) and answer == labels
    return False


def _public_item(item: DrillItem) -> DrillItemPublic:
    return DrillItemPublic(
        id=item.id,
        item_type=item.item_type,
        prompt_json=item.prompt_json,
        order_index=item.order_index,
    )


def _authored_item(item: DrillItem) -> DrillItemAuthored:
    return DrillItemAuthored(
        id=item.id,
        item_type=item.item_type,
        prompt_json=item.prompt_json,
        solution_json=item.solution_json,
        order_index=item.order_index,
    )


async def _tenant_drill(
    db: AsyncSession, drill_id: UUID, tenant_id: UUID, *, published_only: bool
) -> Drill:
    conditions = [Drill.id == drill_id, Drill.tenant_id == tenant_id]
    if published_only:
        conditions.append(Drill.is_published.is_(True))
    drill = await db.scalar(select(Drill).where(*conditions))
    if drill is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Drill not found"
        )
    return drill


async def _curriculum_node(db: AsyncSession, node_id: UUID) -> CurriculumNode:
    node = await db.get(CurriculumNode, node_id)
    if node is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Curriculum node not found",
        )
    return node


async def _record_mistake(
    db: AsyncSession,
    user: User,
    drill: Drill,
    item: DrillItem,
    error_tag: ErrorTag,
) -> MistakeCard:
    card = await db.scalar(
        select(MistakeCard).where(
            MistakeCard.tenant_id == user.tenant_id,
            MistakeCard.student_id == user.id,
            MistakeCard.source_drill_item_id == item.id,
        )
    )
    if card is None:
        card = MistakeCard(
            tenant_id=user.tenant_id,
            student_id=user.id,
            curriculum_node_id=drill.curriculum_node_id,
            source_type=MistakeSourceType.DRILL_AUTO,
            source_drill_item_id=item.id,
            error_tag=error_tag,
            next_review_at=None,
        )
        db.add(card)
    else:
        # Re-enter the due queue immediately instead of duplicating the card.
        card.repetitions = 0
        card.interval_days = 0
        card.next_review_at = None
        card.error_tag = error_tag

    await db.commit()
    await db.refresh(card)
    return card


# ---------------------------------------------------------------------------
# Teacher / admin authoring
# ---------------------------------------------------------------------------


@router.post(
    "",
    response_model=DrillAuthoredDetail,
    status_code=status.HTTP_201_CREATED,
)
async def create_drill(
    payload: DrillCreate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_role(UserRole.TEACHER, UserRole.ADMIN)),
) -> DrillAuthoredDetail:
    """Create a drill, optionally with its items, inside the caller's tenant."""
    await _curriculum_node(db, payload.curriculum_node_id)

    drill = Drill(
        tenant_id=current_user.tenant_id,
        author_id=current_user.id,
        curriculum_node_id=payload.curriculum_node_id,
        title=payload.title,
        is_published=payload.is_published,
    )
    db.add(drill)
    await db.flush()

    for item_payload in payload.items:
        db.add(
            DrillItem(
                drill_id=drill.id,
                item_type=item_payload.item_type,
                prompt_json=item_payload.prompt_json,
                solution_json=item_payload.solution_json,
                order_index=item_payload.order_index,
            )
        )

    await db.commit()
    await db.refresh(drill)

    items = list(
        (
            await db.scalars(
                select(DrillItem)
                .where(DrillItem.drill_id == drill.id)
                .order_by(DrillItem.order_index)
            )
        ).all()
    )
    return DrillAuthoredDetail(
        id=drill.id,
        tenant_id=drill.tenant_id,
        author_id=drill.author_id,
        curriculum_node_id=drill.curriculum_node_id,
        title=drill.title,
        is_published=drill.is_published,
        created_at=drill.created_at,
        items=[_authored_item(item) for item in items],
    )


@router.patch("/{drill_id}", response_model=DrillOut)
async def update_drill(
    drill_id: UUID,
    payload: DrillUpdate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_role(UserRole.TEACHER, UserRole.ADMIN)),
) -> Drill:
    """Update title, publication state or curriculum placement."""
    drill = await _tenant_drill(
        db, drill_id, current_user.tenant_id, published_only=False
    )

    if payload.curriculum_node_id is not None:
        await _curriculum_node(db, payload.curriculum_node_id)
        drill.curriculum_node_id = payload.curriculum_node_id
    if payload.title is not None:
        drill.title = payload.title
    if payload.is_published is not None:
        drill.is_published = payload.is_published

    await db.commit()
    await db.refresh(drill)
    return drill


@router.post(
    "/{drill_id}/items",
    response_model=DrillItemAuthored,
    status_code=status.HTTP_201_CREATED,
)
async def append_item(
    drill_id: UUID,
    payload: DrillItemCreate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_role(UserRole.TEACHER, UserRole.ADMIN)),
) -> DrillItemAuthored:
    """Append one item to an existing drill."""
    drill = await _tenant_drill(
        db, drill_id, current_user.tenant_id, published_only=False
    )

    item = DrillItem(
        drill_id=drill.id,
        item_type=payload.item_type,
        prompt_json=payload.prompt_json,
        solution_json=payload.solution_json,
        order_index=payload.order_index,
    )
    db.add(item)
    await db.commit()
    await db.refresh(item)
    return _authored_item(item)


@router.get("/manage", response_model=list[ManagedDrillOut])
async def list_managed_drills(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_role(UserRole.TEACHER, UserRole.ADMIN)),
) -> list[ManagedDrillOut]:
    """List every drill in the caller's tenant, drafts included.

    Ordered newest first and annotated with the number of items so the
    authoring dashboard can render an accurate summary without N+1 requests.
    """
    rows = await db.execute(
        select(Drill, func.count(DrillItem.id))
        .outerjoin(DrillItem, DrillItem.drill_id == Drill.id)
        .where(Drill.tenant_id == current_user.tenant_id)
        .group_by(Drill.id)
        .order_by(Drill.created_at.desc(), Drill.id)
    )
    return [
        ManagedDrillOut(
            id=drill.id,
            tenant_id=drill.tenant_id,
            author_id=drill.author_id,
            curriculum_node_id=drill.curriculum_node_id,
            title=drill.title,
            is_published=drill.is_published,
            created_at=drill.created_at,
            item_count=item_count,
        )
        for drill, item_count in rows.all()
    ]


@router.delete(
    "/{drill_id}/items/{item_id}", status_code=status.HTTP_204_NO_CONTENT
)
async def delete_drill_item(
    drill_id: UUID,
    item_id: UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_role(UserRole.TEACHER, UserRole.ADMIN)),
) -> Response:
    """Delete one item from a drill owned by the caller's tenant."""
    drill = await _tenant_drill(
        db, drill_id, current_user.tenant_id, published_only=False
    )
    item = await db.scalar(
        select(DrillItem).where(
            DrillItem.id == item_id, DrillItem.drill_id == drill.id
        )
    )
    if item is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Drill item not found"
        )

    # Mistake cards keep their SM-2 state but lose the link to the removed item
    # instead of blocking the delete on a foreign-key violation.
    await db.execute(
        update(MistakeCard)
        .where(MistakeCard.source_drill_item_id == item.id)
        .values(source_drill_item_id=None)
    )
    await db.delete(item)
    await db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


# ---------------------------------------------------------------------------
# Student access
# ---------------------------------------------------------------------------


@router.get("", response_model=list[DrillOut])
async def list_published_drills(
    curriculum_node_id: UUID | None = None,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> list[Drill]:
    """List the tenant's published drills."""
    conditions = [
        Drill.tenant_id == current_user.tenant_id,
        Drill.is_published.is_(True),
    ]
    if curriculum_node_id is not None:
        conditions.append(Drill.curriculum_node_id == curriculum_node_id)

    return list(
        (
            await db.scalars(
                select(Drill).where(*conditions).order_by(Drill.created_at.desc())
            )
        ).all()
    )


@router.get("/{drill_id}", response_model=DrillDetail)
async def get_published_drill(
    drill_id: UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> DrillDetail:
    """Return a published drill without any answer material."""
    drill = await _tenant_drill(
        db, drill_id, current_user.tenant_id, published_only=True
    )
    items = list(
        (
            await db.scalars(
                select(DrillItem)
                .where(DrillItem.drill_id == drill.id)
                .order_by(DrillItem.order_index)
            )
        ).all()
    )
    return DrillDetail(
        id=drill.id,
        tenant_id=drill.tenant_id,
        author_id=drill.author_id,
        curriculum_node_id=drill.curriculum_node_id,
        title=drill.title,
        is_published=drill.is_published,
        created_at=drill.created_at,
        items=[_public_item(item) for item in items],
    )


@router.post(
    "/{drill_id}/items/{item_id}/submit",
    response_model=SubmitResponse,
)
async def submit_answer(
    drill_id: UUID,
    item_id: UUID,
    payload: SubmitRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> SubmitResponse:
    """Grade one answer and auto-capture mistakes into the vault."""
    drill = await _tenant_drill(
        db, drill_id, current_user.tenant_id, published_only=True
    )
    item = await db.scalar(
        select(DrillItem).where(
            DrillItem.id == item_id, DrillItem.drill_id == drill.id
        )
    )
    if item is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Drill item not found"
        )

    is_correct = _is_correct(item, payload.answer)
    mistake_card_id: UUID | None = None

    if not is_correct:
        card = await _record_mistake(
            db,
            current_user,
            drill,
            item,
            payload.error_tag or ErrorTag.CONCEPTUAL_GAP,
        )
        mistake_card_id = card.id

    return SubmitResponse(
        is_correct=is_correct,
        solution=item.solution_json,
        mistake_card_id=mistake_card_id,
    )
