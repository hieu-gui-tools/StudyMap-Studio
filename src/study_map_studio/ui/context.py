"""Application UI dependency container (AppContext)."""

from __future__ import annotations

from dataclasses import dataclass

from study_map_studio.core.config import ConfigManager
from study_map_studio.core.coordinator import TaskCoordinator
from study_map_studio.core.events import EventBus
from study_map_studio.core.paths import DataPaths
from study_map_studio.database.database import DatabaseManager
from study_map_studio.documents.extraction_service import DocumentService
from study_map_studio.export.export_service import ExportService
from study_map_studio.learning.flashcards import FlashcardService
from study_map_studio.learning.progress_tracker import (
    LearningAnalyticsService,
    StudyPlannerService,
)
from study_map_studio.learning.quiz_engine import QuizService
from study_map_studio.learning.study_mode import StudyModeService
from study_map_studio.services.compare_service import CompareService
from study_map_studio.services.demo_seed_service import DemoSeedService
from study_map_studio.services.mindmap_service import MindmapService
from study_map_studio.services.outline_service import OutlineService
from study_map_studio.services.search_service import SearchService
from study_map_studio.services.subject_service import SubjectService
from study_map_studio.services.template_service import TemplateService
from study_map_studio.services.workspace_service import WorkspaceService


@dataclass(slots=True)
class AppContext:
    paths: DataPaths
    config: ConfigManager
    db: DatabaseManager
    coordinator: TaskCoordinator
    event_bus: EventBus
    workspace_id: str
    workspace_service: WorkspaceService
    subject_service: SubjectService
    outline_service: OutlineService
    mindmap_service: MindmapService
    search_service: SearchService
    demo_service: DemoSeedService
    document_service: DocumentService
    export_service: ExportService
    study_mode_service: StudyModeService
    flashcard_service: FlashcardService
    quiz_service: QuizService
    analytics_service: LearningAnalyticsService
    planner_service: StudyPlannerService
    template_service: TemplateService
    compare_service: CompareService
