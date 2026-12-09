"""Domain enumerations shared by models and migrations."""

from enum import Enum


class UserRole(str, Enum):
    STUDENT = "student"
    TEACHER = "teacher"
    ADMIN = "admin"


class CurriculumNodeType(str, Enum):
    MAJOR = "major"
    GRADE = "grade"
    SUBJECT = "subject"
    CHAPTER = "chapter"
    SUBTOPIC = "subtopic"


class DrillItemType(str, Enum):
    MCQ = "mcq"
    TRUE_FALSE_TRAP = "true_false_trap"
    FILL_BLANK = "fill_blank"
    DIAGRAM_LABEL = "diagram_label"


class MistakeSourceType(str, Enum):
    DRILL_AUTO = "drill_auto"
    MANUAL_PHOTO = "manual_photo"


class ErrorTag(str, Enum):
    CONCEPTUAL_GAP = "conceptual_gap"
    FORMULA_SLIP = "formula_slip"
    TRAP_WORDING = "trap_wording"
    TIME_PRESSURE = "time_pressure"
    CARELESS = "careless"
