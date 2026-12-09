"""Tenant-scoped platform user (student / teacher / admin)."""

from typing import TYPE_CHECKING
from uuid import UUID

from sqlalchemy import BigInteger, ForeignKey, Index, String, text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, TimestampMixin, UUIDPrimaryKeyMixin, pg_enum
from app.models.enums import UserRole

if TYPE_CHECKING:
    from app.models.drill import Drill
    from app.models.mistake import MistakeCard
    from app.models.review import ReviewLog
    from app.models.tenant import Tenant


class User(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "users"
    __table_args__ = (
        # A Bale account is unique inside a tenant, but many users may have
        # no linked Bale account yet (NULLs are excluded from the index).
        Index(
            "uq_users_tenant_bale_user_id",
            "tenant_id",
            "bale_user_id",
            unique=True,
            postgresql_where=text("bale_user_id IS NOT NULL"),
        ),
    )

    tenant_id: Mapped[UUID] = mapped_column(
        ForeignKey("tenants.id"), nullable=False, index=True
    )
    bale_user_id: Mapped[int | None] = mapped_column(BigInteger, nullable=True, index=True)
    phone_number: Mapped[str | None] = mapped_column(String(20), nullable=True)
    full_name: Mapped[str] = mapped_column(String(255), nullable=False)
    role: Mapped[UserRole] = mapped_column(
        pg_enum(UserRole, "user_role"),
        nullable=False,
        default=UserRole.STUDENT,
    )

    tenant: Mapped["Tenant"] = relationship(back_populates="users")
    authored_drills: Mapped[list["Drill"]] = relationship(back_populates="author")
    mistake_cards: Mapped[list["MistakeCard"]] = relationship(back_populates="student")
    review_logs: Mapped[list["ReviewLog"]] = relationship(back_populates="student")

    def __repr__(self) -> str:  # pragma: no cover - debugging helper
        return f"<User id={self.id} role={self.role}>"
