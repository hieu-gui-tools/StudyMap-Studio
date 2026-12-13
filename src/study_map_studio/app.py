"""Application bootstrapper for StudyMap Studio."""

from __future__ import annotations

import ctypes
import os
import sys

from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QApplication

from study_map_studio.core.config import ConfigManager
from study_map_studio.core.constants import APP_NAME, APP_USER_MODEL_ID, APP_VERSION
from study_map_studio.core.coordinator import TaskCoordinator
from study_map_studio.core.events import EventBus
from study_map_studio.core.logging_setup import setup_logging
from study_map_studio.core.paths import DataPaths, resolve_app_icon_path
from study_map_studio.core.single_instance import SingleInstanceManager
from study_map_studio.database.database import DatabaseManager
from study_map_studio.database.migrations.migrations_runner import run_migrations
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
from study_map_studio.ui.context import AppContext
from study_map_studio.ui.themes.app_theme import apply_early_theme
from study_map_studio.ui.windows.main_window import StudyMapMainWindow


def _set_windows_app_user_model_id() -> None:
    if os.name == "nt":
        try:
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(APP_USER_MODEL_ID)
        except Exception:
            pass


def build_context(paths: DataPaths | None = None) -> AppContext:
    resolved_paths = paths or DataPaths.resolve()
    setup_logging(resolved_paths.log_path)
    config = ConfigManager(resolved_paths.config_path)
    db = DatabaseManager(resolved_paths.db_path)
    run_migrations(db.url)

    ws_svc = WorkspaceService(db)
    ws = ws_svc.ensure_default_workspace(config.get("active_workspace_id"))
    if config.get("active_workspace_id") != ws.id:
        config.set("active_workspace_id", ws.id, persist=True)

    outline_svc = OutlineService(db)
    mindmap_svc = MindmapService(db)
    tpl_svc = TemplateService(db, mindmap_svc)
    tpl_svc.ensure_builtin_templates()

    return AppContext(
        paths=resolved_paths,
        config=config,
        db=db,
        coordinator=TaskCoordinator(),
        event_bus=EventBus(),
        workspace_id=ws.id,
        workspace_service=ws_svc,
        subject_service=SubjectService(db),
        outline_service=outline_svc,
        mindmap_service=mindmap_svc,
        search_service=SearchService(db),
        demo_service=DemoSeedService(db),
        document_service=DocumentService(db, resolved_paths.documents_dir),
        export_service=ExportService(db, mindmap_svc, outline_svc),
        study_mode_service=StudyModeService(db),
        flashcard_service=FlashcardService(db, mindmap_svc),
        quiz_service=QuizService(db, mindmap_svc),
        analytics_service=LearningAnalyticsService(db),
        planner_service=StudyPlannerService(db),
        template_service=tpl_svc,
        compare_service=CompareService(mindmap_svc),
    )


def main(argv: list[str] | None = None) -> int:
    _set_windows_app_user_model_id()
    app = QApplication(argv or sys.argv)
    app.setApplicationName(APP_NAME)
    app.setApplicationVersion(APP_VERSION)
    app.setQuitOnLastWindowClosed(False)

    single_instance = SingleInstanceManager()
    if single_instance.try_notify_existing():
        return 0
    single_instance.start_listening()

    icon_path = resolve_app_icon_path()
    app_icon = QIcon(str(icon_path)) if icon_path else QIcon()
    if not app_icon.isNull():
        app.setWindowIcon(app_icon)

    ctx = build_context()
    apply_early_theme(app, ctx.config.get("theme", "light"))

    window = StudyMapMainWindow(ctx, app_icon, single_instance=single_instance)
    single_instance.activate_requested.connect(window.restore_from_tray)
    window.show_on_startup()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
