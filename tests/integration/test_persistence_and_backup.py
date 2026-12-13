"""Integration tests for full close/reopen SQLite persistence, Demo Seed, Backup & Restore."""

from __future__ import annotations

from pathlib import Path

from study_map_studio.database.database import DatabaseManager
from study_map_studio.services.mindmap_service import MindmapService
from study_map_studio.services.outline_service import OutlineService
from study_map_studio.services.workspace_service import WorkspaceService
from study_map_studio.ui.context import AppContext


def test_demo_seed_persistence_across_reopen_and_backup_restore(
    app_ctx: AppContext, tmp_path: Path
) -> None:
    outline_id = app_ctx.demo_service.seed_physiology_demo(app_ctx.workspace_id)
    rows, kpi = app_ctx.outline_service.get_outline_questions(outline_id)
    assert kpi.total == 20
    assert kpi.with_mindmap >= 1

    # Backup before modifying
    backup_file = tmp_path / "backups" / "test_backup.db"
    app_ctx.db.backup_to(backup_file)
    assert backup_file.is_file()

    # Delete a question, then restore backup and confirm all 20 questions return
    app_ctx.outline_service.delete_question(rows[-1].id)
    _, kpi_after_del = app_ctx.outline_service.get_outline_questions(outline_id)
    assert kpi_after_del.total == 19

    app_ctx.db.restore_from(backup_file)

    # Reopen a brand new DatabaseManager on the same file to simulate app restart
    db2 = DatabaseManager(app_ctx.paths.db_path)
    try:
        ws_svc2 = WorkspaceService(db2)
        out_svc2 = OutlineService(db2)
        mm_svc2 = MindmapService(db2)

        summary = ws_svc2.get_dashboard_summary(app_ctx.workspace_id)
        assert summary.total_questions == 20
        assert summary.total_mindmaps == 2

        rows2, _ = out_svc2.get_outline_questions(outline_id)
        assert len(rows2) == 20
        q1_mm = mm_svc2.load_mindmap(rows2[0].mindmap_id or "")
        assert len(q1_mm.nodes) >= 10
        assert len(q1_mm.view_state.expanded_ids) >= 2
    finally:
        db2.dispose()
