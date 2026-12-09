"""Mistake Vault cards with embedded SM-2 spaced-repetition state."""

from datetime import datetime
from typing import TYPE_CHECKING
from uuid import UUID

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import (
    Base,
    TimestampMixin,
    UUIDPrimaryKeyMixin,
    pg_enum,
    utcnow,
)
from app.models.enums import ErrorTag, MistakeSourceType

if TYPE_CHECKING:
    from app.models.curriculum import CurriculumNode
    from app.models.drill import DrillItem
    from app.models.review import ReviewLog
    from app.models.tenant import Tenant
    from app.models.user import User


class MistakeCard(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "mistake_cards"
    __table_args__ = (
        CheckConstraint("ease_factor >= 1.3", name="ease_factor_min"),
        CheckConstraint("interval_days >= 0", name="interval_days_non_negative"),
        CheckConstraint("repetitions >= 0", name="repetitions_non_negative"),
    )

    tenant_id: Mapped[UUID] = mapped_column(
        ForeignKey("tenants.id"), nullable=False, index=True
    )
    student_id: Mapped[UUID] = mapped_column(
        ForeignKey("users.id"), nullable=False, index=True
    )
    curriculum_node_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("curriculum_nodes.id"), nullable=True, index=True
    )
    source_type: Mapped[MistakeSourceType] = mapped_column(
        pg_enum(MistakeSourceType, "mistake_source_type"), nullable=False
    )
    source_drill_item_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("drill_items.id"), nullable=True
    )
    error_tag: Mapped[ErrorTag] = mapped_column(
        pg_enum(ErrorTag, "error_tag"), nullable=False
    )
    image_s3_key: Mapped[str | None] = mapped_column(String(512), nullable=True)
    # Populated later by the OCR pipeline for manual_photo cards.
    question_text: Mapped[str | None] = mapped_column(Text, nullable=True)
    user_notes: Mapped[str | None] = mapped_column(Text, nullable=True)

    # --- SM-2 state (kept on the card for O(1) due-queue scans) ------------
    ease_factor: Mapped[float] = mapped_column(
        Float, nullable=False, default=2.5, server_default="2.5"
    )
    interval_days: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, server_default="0"
    )
    repetitions: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, server_default="0"
    )
    # NULL means "never reviewed / not yet scheduled"; the review queue will
    # treat such cards as due immediately.
    next_review_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True, index=True
    )

    tenant: Mapped["Tenant"] = relationship(back_populates="mistake_cards")
    student: Mapped["User"] = relationship(back_populates="mistake_cards")
    curriculum_node: Mapped["CurriculumNode | None"] = relationship(
        back_populates="mistake_cards"
    )
    source_drill_item: Mapped["DrillItem | None"] = relationship(
        back_populates="mistake_cards"
    )
    review_logs: Mapped[list["ReviewLog"]] = relationship(
        back_populates="mistake_card", cascade="all, delete-orphan"
    )

    def __repr__(self) -> str:  # pragma: no cover - debugging helper
        return f"<MistakeCard id={self.id} tag={self.error_tag} due={self.next_review_at}>"
