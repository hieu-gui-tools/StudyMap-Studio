"""Import all ORM models so SQLAlchemy metadata and Alembic inspect all tables."""

from study_map_studio.models.course import Course
from study_map_studio.models.document import Document, DocumentChunk, DocumentPage
from study_map_studio.models.export import ExportHistory, MindmapTemplate
from study_map_studio.models.learning import AuditLog, Bookmark, Note, SettingEntry
from study_map_studio.models.mindmap import (
    Mindmap,
    MindmapSource,
    MindmapVersion,
    MindmapViewState,
)
from study_map_studio.models.mindmap_node import MindmapNode
from study_map_studio.models.outline import OutlineSet
from study_map_studio.models.question import Question, QuestionTag, Tag
from study_map_studio.models.study import (
    Flashcard,
    QuizAttempt,
    QuizOption,
    QuizQuestion,
    QuizSet,
    ReviewSchedule,
    StudyPlan,
    StudyProgress,
    StudySession,
)
from study_map_studio.models.subject import Subject
from study_map_studio.models.topic import Topic
from study_map_studio.models.workspace import Workspace

__all__ = [
    "AuditLog",
    "Bookmark",
    "Course",
    "Document",
    "DocumentChunk",
    "DocumentPage",
    "ExportHistory",
    "Flashcard",
    "Mindmap",
    "MindmapNode",
    "MindmapSource",
    "MindmapTemplate",
    "MindmapVersion",
    "MindmapViewState",
    "Note",
    "OutlineSet",
    "Question",
    "QuestionTag",
    "QuizAttempt",
    "QuizOption",
    "QuizQuestion",
    "QuizSet",
    "ReviewSchedule",
    "SettingEntry",
    "StudyPlan",
    "StudyProgress",
    "StudySession",
    "Subject",
    "Tag",
    "Topic",
    "Workspace",
]
