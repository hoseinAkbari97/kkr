"""Immutable audit log of SRS reviews and drill attempts."""

from datetime import datetime
from typing import TYPE_CHECKING
from uuid import UUID

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    SmallInteger,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, UUIDPrimaryKeyMixin, utcnow

if TYPE_CHECKING:
    from app.models.mistake import MistakeCard
    from app.models.tenant import Tenant
    from app.models.user import User


class ReviewLog(UUIDPrimaryKeyMixin, Base):
    __tablename__ = "review_logs"
    __table_args__ = (
        CheckConstraint(
            "quality_rating >= 0 AND quality_rating <= 5",
            name="quality_rating_range",
        ),
    )

    tenant_id: Mapped[UUID] = mapped_column(
        ForeignKey("tenants.id"), nullable=False, index=True
    )
    student_id: Mapped[UUID] = mapped_column(
        ForeignKey("users.id"), nullable=False, index=True
    )
    mistake_card_id: Mapped[UUID] = mapped_column(
        ForeignKey("mistake_cards.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    quality_rating: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    reviewed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=utcnow,
        server_default=func.now(),
        index=True,
    )

    tenant: Mapped["Tenant"] = relationship(back_populates="review_logs")
    student: Mapped["User"] = relationship(back_populates="review_logs")
    mistake_card: Mapped["MistakeCard"] = relationship(back_populates="review_logs")

    def __repr__(self) -> str:  # pragma: no cover - debugging helper
        return f"<ReviewLog card={self.mistake_card_id} q={self.quality_rating}>"
