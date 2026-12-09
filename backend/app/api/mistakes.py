"""Mistake Vault: manual capture, due queue and SM-2 reviews.

Every query is scoped to both ``tenant_id`` and ``student_id``; a card that
belongs to another student or tenant is indistinguishable from a missing one.
"""

from __future__ import annotations

from datetime import datetime
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user
from app.core.database import get_db
from app.models import MistakeCard, ReviewLog, User
from app.models.base import utcnow
from app.models.enums import ErrorTag, MistakeSourceType
from app.services.srs import calculate_sm2
from app.services.storage import StorageError, generate_presigned_download

router = APIRouter(prefix="/api/v1/mistakes", tags=["mistakes"])

MAX_PAGE_SIZE = 100


class MistakeCreate(BaseModel):
    curriculum_node_id: UUID | None = None
    error_tag: ErrorTag
    image_s3_key: str | None = None
    question_text: str | None = None
    user_notes: str | None = None


class MistakeOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    tenant_id: UUID
    student_id: UUID
    curriculum_node_id: UUID | None
    source_type: MistakeSourceType
    source_drill_item_id: UUID | None
    error_tag: ErrorTag
    image_s3_key: str | None
    image_url: str | None = None
    question_text: str | None
    user_notes: str | None
    ease_factor: float
    interval_days: int
    repetitions: int
    next_review_at: datetime | None
    created_at: datetime


class MistakeList(BaseModel):
    items: list[MistakeOut]
    total: int
    limit: int
    offset: int


class DueMistakes(BaseModel):
    items: list[MistakeOut]
    total: int


class ReviewRequest(BaseModel):
    quality_rating: int = Field(ge=0, le=5)


def _to_out(card: MistakeCard) -> MistakeOut:
    image_url: str | None = None
    if card.image_s3_key:
        try:
            image_url = generate_presigned_download(card.image_s3_key)
        except StorageError:  # pragma: no cover - misconfigured storage
            image_url = None
    return MistakeOut(
        id=card.id,
        tenant_id=card.tenant_id,
        student_id=card.student_id,
        curriculum_node_id=card.curriculum_node_id,
        source_type=card.source_type,
        source_drill_item_id=card.source_drill_item_id,
        error_tag=card.error_tag,
        image_s3_key=card.image_s3_key,
        image_url=image_url,
        question_text=card.question_text,
        user_notes=card.user_notes,
        ease_factor=card.ease_factor,
        interval_days=card.interval_days,
        repetitions=card.repetitions,
        next_review_at=card.next_review_at,
        created_at=card.created_at,
    )


async def _owned_card(
    db: AsyncSession, card_id: UUID, user: User
) -> MistakeCard:
    card = await db.scalar(
        select(MistakeCard).where(
            MistakeCard.id == card_id,
            MistakeCard.tenant_id == user.tenant_id,
            MistakeCard.student_id == user.id,
        )
    )
    if card is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Mistake card not found"
        )
    return card


@router.post("", response_model=MistakeOut, status_code=status.HTTP_201_CREATED)
async def create_mistake(
    payload: MistakeCreate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> MistakeOut:
    """Capture a manual mistake; it is due for review immediately."""
    if payload.image_s3_key:
        expected_prefix = (
            f"tenants/{current_user.tenant_id}/users/{current_user.id}/"
        )
        if not payload.image_s3_key.startswith(expected_prefix):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="image_s3_key is outside the user's media prefix",
            )

    card = MistakeCard(
        tenant_id=current_user.tenant_id,
        student_id=current_user.id,
        curriculum_node_id=payload.curriculum_node_id,
        source_type=MistakeSourceType.MANUAL_PHOTO,
        error_tag=payload.error_tag,
        image_s3_key=payload.image_s3_key,
        question_text=payload.question_text,
        user_notes=payload.user_notes,
        next_review_at=None,
    )
    db.add(card)
    await db.commit()
    await db.refresh(card)
    return _to_out(card)


@router.get("", response_model=MistakeList)
async def list_mistakes(
    curriculum_node_id: UUID | None = Query(default=None),
    error_tag: ErrorTag | None = Query(default=None),
    source_type: MistakeSourceType | None = Query(default=None),
    limit: int = Query(default=20, ge=1, le=MAX_PAGE_SIZE),
    offset: int = Query(default=0, ge=0),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> MistakeList:
    """List the current student's cards, newest first."""
    conditions = [
        MistakeCard.tenant_id == current_user.tenant_id,
        MistakeCard.student_id == current_user.id,
    ]
    if curriculum_node_id is not None:
        conditions.append(MistakeCard.curriculum_node_id == curriculum_node_id)
    if error_tag is not None:
        conditions.append(MistakeCard.error_tag == error_tag)
    if source_type is not None:
        conditions.append(MistakeCard.source_type == source_type)

    total = await db.scalar(
        select(func.count()).select_from(MistakeCard).where(*conditions)
    )
    cards = list(
        (
            await db.scalars(
                select(MistakeCard)
                .where(*conditions)
                .order_by(MistakeCard.created_at.desc(), MistakeCard.id)
                .limit(limit)
                .offset(offset)
            )
        ).all()
    )

    return MistakeList(
        items=[_to_out(card) for card in cards],
        total=total or 0,
        limit=limit,
        offset=offset,
    )


@router.get("/due", response_model=DueMistakes)
async def due_mistakes(
    limit: int = Query(default=20, ge=1, le=MAX_PAGE_SIZE),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> DueMistakes:
    """Cards that are unscheduled or whose review time has passed."""
    now = utcnow()
    cards = list(
        (
            await db.scalars(
                select(MistakeCard)
                .where(
                    MistakeCard.tenant_id == current_user.tenant_id,
                    MistakeCard.student_id == current_user.id,
                    or_(
                        MistakeCard.next_review_at.is_(None),
                        MistakeCard.next_review_at <= now,
                    ),
                )
                .order_by(
                    MistakeCard.next_review_at.asc().nullsfirst(),
                    MistakeCard.created_at,
                )
                .limit(limit)
            )
        ).all()
    )
    return DueMistakes(items=[_to_out(card) for card in cards], total=len(cards))


@router.post("/{card_id}/review", response_model=MistakeOut)
async def review_mistake(
    card_id: UUID,
    payload: ReviewRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> MistakeOut:
    """Apply SM-2 and append an immutable review log in one transaction."""
    card = await _owned_card(db, card_id, current_user)
    now = utcnow()

    result = calculate_sm2(
        ease_factor=card.ease_factor,
        interval_days=card.interval_days,
        repetitions=card.repetitions,
        quality=payload.quality_rating,
        now=now,
    )

    card.ease_factor = result.ease_factor
    card.interval_days = result.interval_days
    card.repetitions = result.repetitions
    card.next_review_at = result.next_review_at

    db.add(
        ReviewLog(
            tenant_id=current_user.tenant_id,
            student_id=current_user.id,
            mistake_card_id=card.id,
            quality_rating=payload.quality_rating,
            reviewed_at=now,
        )
    )
    await db.commit()
    await db.refresh(card)
    return _to_out(card)


@router.delete("/{card_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_mistake(
    card_id: UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> Response:
    """Delete a card; its review logs cascade."""
    card = await _owned_card(db, card_id, current_user)
    await db.delete(card)
    await db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
