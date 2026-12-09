"""Tenant (organization / B2C workspace) model."""

from typing import TYPE_CHECKING

from sqlalchemy import Boolean, String, false, true
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, TimestampMixin, UUIDPrimaryKeyMixin

if TYPE_CHECKING:
    from app.models.drill import Drill
    from app.models.mistake import MistakeCard
    from app.models.review import ReviewLog
    from app.models.user import User


class Tenant(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "tenants"

    slug: Mapped[str] = mapped_column(String(64), unique=True, index=True, nullable=False)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    is_default_b2c: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default=false()
    )
    bale_bot_token_encrypted: Mapped[str | None] = mapped_column(String(1024), nullable=True)
    bale_bot_username: Mapped[str | None] = mapped_column(String(64), nullable=True)
    # Shared secret Bale echoes back in X-Bale-Bot-Api-Secret-Token. NULL means
    # the webhook accepts unsigned updates (local development only).
    bale_webhook_secret: Mapped[str | None] = mapped_column(String(128), nullable=True)
    is_active: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True, server_default=true()
    )

    users: Mapped[list["User"]] = relationship(back_populates="tenant")
    drills: Mapped[list["Drill"]] = relationship(back_populates="tenant")
    mistake_cards: Mapped[list["MistakeCard"]] = relationship(back_populates="tenant")
    review_logs: Mapped[list["ReviewLog"]] = relationship(back_populates="tenant")

    def __repr__(self) -> str:  # pragma: no cover - debugging helper
        return f"<Tenant slug={self.slug!r} active={self.is_active}>"
