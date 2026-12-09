"""Global, shared curriculum taxonomy tree (majors, grades, subjects...)."""

from typing import TYPE_CHECKING
from uuid import UUID

from sqlalchemy import ForeignKey, Integer, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, UUIDPrimaryKeyMixin, pg_enum
from app.models.enums import CurriculumNodeType

if TYPE_CHECKING:
    from app.models.drill import Drill
    from app.models.mistake import MistakeCard


class CurriculumNode(UUIDPrimaryKeyMixin, Base):
    __tablename__ = "curriculum_nodes"

    parent_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("curriculum_nodes.id", ondelete="CASCADE"),
        nullable=True,
        index=True,
    )
    node_type: Mapped[CurriculumNodeType] = mapped_column(
        pg_enum(CurriculumNodeType, "curriculum_node_type"), nullable=False
    )
    title_fa: Mapped[str] = mapped_column(String(255), nullable=False)
    order_index: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, server_default="0"
    )

    parent: Mapped["CurriculumNode | None"] = relationship(
        back_populates="children", remote_side="CurriculumNode.id"
    )
    children: Mapped[list["CurriculumNode"]] = relationship(
        back_populates="parent", cascade="all, delete-orphan"
    )
    drills: Mapped[list["Drill"]] = relationship(back_populates="curriculum_node")
    mistake_cards: Mapped[list["MistakeCard"]] = relationship(
        back_populates="curriculum_node"
    )

    def __repr__(self) -> str:  # pragma: no cover - debugging helper
        return f"<CurriculumNode {self.node_type}={self.title_fa!r}>"
