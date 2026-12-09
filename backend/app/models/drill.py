"""Teacher-authored drills (active-recall sets) and their items."""

from typing import TYPE_CHECKING, Any
from uuid import UUID

from sqlalchemy import Boolean, ForeignKey, Integer, String, false
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.ext.mutable import MutableDict
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, TimestampMixin, UUIDPrimaryKeyMixin, pg_enum
from app.models.enums import DrillItemType

if TYPE_CHECKING:
    from app.models.curriculum import CurriculumNode
    from app.models.mistake import MistakeCard
    from app.models.tenant import Tenant
    from app.models.user import User


class Drill(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "drills"

    tenant_id: Mapped[UUID] = mapped_column(
        ForeignKey("tenants.id"), nullable=False, index=True
    )
    author_id: Mapped[UUID] = mapped_column(ForeignKey("users.id"), nullable=False)
    curriculum_node_id: Mapped[UUID] = mapped_column(
        ForeignKey("curriculum_nodes.id"), nullable=False, index=True
    )
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    is_published: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default=false()
    )

    tenant: Mapped["Tenant"] = relationship(back_populates="drills")
    author: Mapped["User"] = relationship(back_populates="authored_drills")
    curriculum_node: Mapped["CurriculumNode"] = relationship(back_populates="drills")
    items: Mapped[list["DrillItem"]] = relationship(
        back_populates="drill",
        cascade="all, delete-orphan",
        order_by="DrillItem.order_index",
    )

    def __repr__(self) -> str:  # pragma: no cover - debugging helper
        return f"<Drill {self.title!r} published={self.is_published}>"


class DrillItem(UUIDPrimaryKeyMixin, Base):
    __tablename__ = "drill_items"

    drill_id: Mapped[UUID] = mapped_column(
        ForeignKey("drills.id", ondelete="CASCADE"), nullable=False, index=True
    )
    item_type: Mapped[DrillItemType] = mapped_column(
        pg_enum(DrillItemType, "drill_item_type"), nullable=False
    )
    # Structured payloads keep a stable shape for the future AI parser while
    # remaining flexible enough for LaTeX, options and S3 image references.
    prompt_json: Mapped[dict[str, Any]] = mapped_column(
        MutableDict.as_mutable(JSONB), nullable=False
    )
    solution_json: Mapped[dict[str, Any]] = mapped_column(
        MutableDict.as_mutable(JSONB), nullable=False
    )
    order_index: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, server_default="0"
    )

    drill: Mapped["Drill"] = relationship(back_populates="items")
    mistake_cards: Mapped[list["MistakeCard"]] = relationship(
        back_populates="source_drill_item"
    )

    def __repr__(self) -> str:  # pragma: no cover - debugging helper
        return f"<DrillItem id={self.id} type={self.item_type}>"
