"""Teacher/admin analytics: cohort weakness aggregation.

Every query is scoped to the caller's tenant. Students are rejected by the
role guard before any data is read.
"""

from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import require_role
from app.core.database import get_db
from app.models import CurriculumNode, MistakeCard, User
from app.models.base import utcnow
from app.models.enums import UserRole

router = APIRouter(prefix="/api/v1/analytics", tags=["analytics"])


class CohortWeaknessRow(BaseModel):
    curriculum_node_id: UUID
    title_fa: str
    total_mistakes: int
    due_mistakes: int
    affected_students: int
    avg_ease_factor: float
    error_tag_breakdown: dict[str, int]


@router.get("/cohort-weakness", response_model=list[CohortWeaknessRow])
async def cohort_weakness(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_role(UserRole.TEACHER, UserRole.ADMIN)),
) -> list[CohortWeaknessRow]:
    """Group the tenant's Mistake Vault cards by curriculum node.

    Rows are ordered by ``total_mistakes`` descending. ``due_mistakes`` counts
    unscheduled cards or cards whose ``next_review_at`` has already passed.
    """
    now = utcnow()

    totals = await db.execute(
        select(
            MistakeCard.curriculum_node_id,
            CurriculumNode.title_fa,
            func.count(MistakeCard.id).label("total_mistakes"),
            func.count(MistakeCard.id)
            .filter(
                or_(
                    MistakeCard.next_review_at.is_(None),
                    MistakeCard.next_review_at <= now,
                )
            )
            .label("due_mistakes"),
            func.count(func.distinct(MistakeCard.student_id)).label(
                "affected_students"
            ),
            func.avg(MistakeCard.ease_factor).label("avg_ease_factor"),
        )
        .join(CurriculumNode, CurriculumNode.id == MistakeCard.curriculum_node_id)
        .where(
            MistakeCard.tenant_id == current_user.tenant_id,
            MistakeCard.curriculum_node_id.is_not(None),
        )
        .group_by(MistakeCard.curriculum_node_id, CurriculumNode.title_fa)
        .order_by(func.count(MistakeCard.id).desc(), CurriculumNode.title_fa)
    )

    tag_rows = await db.execute(
        select(
            MistakeCard.curriculum_node_id,
            MistakeCard.error_tag,
            func.count(MistakeCard.id),
        )
        .where(
            MistakeCard.tenant_id == current_user.tenant_id,
            MistakeCard.curriculum_node_id.is_not(None),
        )
        .group_by(MistakeCard.curriculum_node_id, MistakeCard.error_tag)
    )

    breakdown: dict[UUID, dict[str, int]] = {}
    for node_id, error_tag, count in tag_rows.all():
        tag_value = getattr(error_tag, "value", str(error_tag))
        breakdown.setdefault(node_id, {})[tag_value] = count

    rows: list[CohortWeaknessRow] = []
    for (
        node_id,
        title_fa,
        total_mistakes,
        due_mistakes,
        affected_students,
        avg_ease_factor,
    ) in totals.all():
        rows.append(
            CohortWeaknessRow(
                curriculum_node_id=node_id,
                title_fa=title_fa,
                total_mistakes=total_mistakes,
                due_mistakes=due_mistakes,
                affected_students=affected_students,
                avg_ease_factor=round(float(avg_ease_factor or 0.0), 2),
                error_tag_breakdown=breakdown.get(node_id, {}),
            )
        )
    return rows
