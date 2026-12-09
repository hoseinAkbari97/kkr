"""Read-only access to the shared curriculum taxonomy."""

from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, ConfigDict
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user
from app.core.database import get_db
from app.models import CurriculumNode, User
from app.models.enums import CurriculumNodeType

router = APIRouter(prefix="/api/v1/curriculum", tags=["curriculum"])


class CurriculumNodeOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    parent_id: UUID | None
    node_type: CurriculumNodeType
    title_fa: str
    order_index: int


class CurriculumTreeNode(CurriculumNodeOut):
    children: list["CurriculumTreeNode"] = []


CurriculumTreeNode.model_rebuild()


def _ordered_nodes_query():
    return select(CurriculumNode).order_by(
        CurriculumNode.order_index, CurriculumNode.title_fa
    )


@router.get("/nodes", response_model=list[CurriculumNodeOut])
async def list_nodes(
    parent_id: UUID | None = Query(default=None),
    db: AsyncSession = Depends(get_db),
    _: User = Depends(get_current_user),
) -> list[CurriculumNode]:
    """List root nodes, or the children of ``parent_id`` when supplied."""
    stmt = _ordered_nodes_query()
    if parent_id is None:
        stmt = stmt.where(CurriculumNode.parent_id.is_(None))
    else:
        stmt = stmt.where(CurriculumNode.parent_id == parent_id)

    return list((await db.scalars(stmt)).all())


@router.get("/tree", response_model=list[CurriculumTreeNode])
async def curriculum_tree(
    db: AsyncSession = Depends(get_db),
    _: User = Depends(get_current_user),
) -> list[CurriculumTreeNode]:
    """Return the whole taxonomy as a nested tree."""
    nodes = list((await db.scalars(_ordered_nodes_query())).all())

    # Build response objects explicitly: reading ORM relationships here would
    # trigger lazy loads (and MissingGreenlet) outside the async execution path.
    by_id: dict[UUID, CurriculumTreeNode] = {
        node.id: CurriculumTreeNode(
            id=node.id,
            parent_id=node.parent_id,
            node_type=node.node_type,
            title_fa=node.title_fa,
            order_index=node.order_index,
            children=[],
        )
        for node in nodes
    }

    roots: list[CurriculumTreeNode] = []
    for node in nodes:
        item = by_id[node.id]
        parent = by_id.get(node.parent_id) if node.parent_id else None
        if parent is None:
            roots.append(item)
        else:
            parent.children.append(item)

    return roots
