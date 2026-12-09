"""Idempotent seed data for local development.

Usage (from the ``backend/`` directory, with Postgres running and migrated):

    python scripts/seed.py

Safe to run repeatedly: rows are matched by natural keys, never duplicated.
"""

import asyncio
import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from sqlalchemy import select  # noqa: E402
from sqlalchemy.ext.asyncio import AsyncSession  # noqa: E402

from app.core.database import AsyncSessionLocal, engine  # noqa: E402
from app.models import CurriculumNode, Tenant  # noqa: E402
from app.models.enums import CurriculumNodeType  # noqa: E402

DEFAULT_TENANT_SLUG = "default"
DEFAULT_TENANT_NAME = "پیش‌فرض (B2C)"

# Experimental Sciences -> Grade 12 -> Biology -> Chapter 1 -> 2 subtopics
CURRICULUM_TREE: dict = {
    "node_type": CurriculumNodeType.MAJOR,
    "title_fa": "علوم تجربی",
    "order_index": 1,
    "children": [
        {
            "node_type": CurriculumNodeType.GRADE,
            "title_fa": "دوازدهم",
            "order_index": 12,
            "children": [
                {
                    "node_type": CurriculumNodeType.SUBJECT,
                    "title_fa": "زیست‌شناسی",
                    "order_index": 1,
                    "children": [
                        {
                            "node_type": CurriculumNodeType.CHAPTER,
                            "title_fa": "فصل ۱: مولکول‌های اطلاعاتی",
                            "order_index": 1,
                            "children": [
                                {
                                    "node_type": CurriculumNodeType.SUBTOPIC,
                                    "title_fa": "ساختار مولکول DNA",
                                    "order_index": 1,
                                },
                                {
                                    "node_type": CurriculumNodeType.SUBTOPIC,
                                    "title_fa": "همانندسازی DNA",
                                    "order_index": 2,
                                },
                            ],
                        }
                    ],
                }
            ],
        }
    ],
}


def _node_query(
    node_type: CurriculumNodeType, title_fa: str, parent_id
):
    stmt = select(CurriculumNode).where(
        CurriculumNode.node_type == node_type,
        CurriculumNode.title_fa == title_fa,
    )
    if parent_id is None:
        stmt = stmt.where(CurriculumNode.parent_id.is_(None))
    else:
        stmt = stmt.where(CurriculumNode.parent_id == parent_id)
    return stmt


async def get_or_create_default_tenant(session: AsyncSession) -> Tenant:
    tenant = await session.scalar(
        select(Tenant).where(Tenant.slug == DEFAULT_TENANT_SLUG)
    )
    if tenant is not None:
        print(f"[seed] tenant '{DEFAULT_TENANT_SLUG}' already exists (id={tenant.id})")
        return tenant

    tenant = Tenant(
        slug=DEFAULT_TENANT_SLUG,
        name=DEFAULT_TENANT_NAME,
        is_default_b2c=True,
    )
    session.add(tenant)
    await session.flush()
    print(f"[seed] created tenant '{DEFAULT_TENANT_SLUG}' (id={tenant.id})")
    return tenant


async def seed_curriculum_level(
    session: AsyncSession, spec: dict, parent_id=None
) -> CurriculumNode:
    node = await session.scalar(
        _node_query(spec["node_type"], spec["title_fa"], parent_id)
    )
    if node is None:
        node = CurriculumNode(
            parent_id=parent_id,
            node_type=spec["node_type"],
            title_fa=spec["title_fa"],
            order_index=spec["order_index"],
        )
        session.add(node)
        await session.flush()
        print(f"[seed] created {spec['node_type'].value}: {spec['title_fa']}")
    else:
        print(f"[seed] {spec['node_type'].value} already exists: {spec['title_fa']}")

    for child_spec in spec.get("children", []):
        await seed_curriculum_level(session, child_spec, parent_id=node.id)

    return node


async def run_seed() -> None:
    async with AsyncSessionLocal() as session:
        try:
            await get_or_create_default_tenant(session)
            await seed_curriculum_level(session, CURRICULUM_TREE)
            await session.commit()
        except Exception:
            await session.rollback()
            raise
    print("[seed] done")


async def main() -> None:
    try:
        await run_seed()
    finally:
        await engine.dispose()


if __name__ == "__main__":
    asyncio.run(main())
