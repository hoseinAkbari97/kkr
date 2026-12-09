"""Import every model so ``Base.metadata`` is complete for Alembic."""

from app.models.base import Base
from app.models.curriculum import CurriculumNode
from app.models.drill import Drill, DrillItem
from app.models.mistake import MistakeCard
from app.models.review import ReviewLog
from app.models.tenant import Tenant
from app.models.user import User

__all__ = [
    "Base",
    "CurriculumNode",
    "Drill",
    "DrillItem",
    "MistakeCard",
    "ReviewLog",
    "Tenant",
    "User",
]
