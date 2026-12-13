"""GUI integration tests covering all 11 FluentWindow pages, Light/Dark themes & Phase 2-5 dialogs."""

from __future__ import annotations

import json

from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QWidget

from study_map_studio.ui.context import AppContext
from study_map_studio.ui.dialogs.ai_studio_dialog import AIStudioDialog
from study_map_studio.ui.dialogs.export_studio_dialog import ExportStudioDialog
from study_map_studio.ui.windows.main_window import StudyMapMainWindow


def _avg_luma(widget: QWidget) -> float:
    img = widget.grab().toImage()
    total, count = 0.0, 0
    for y in range(0, img.height(), 14):
        for x in range(0, img.width(), 14):
            c = img.pixelColor(x, y)
            total += 0.299 * c.red() + 0.587 * c.green() + 0.114 * c.blue()
            count += 1
    return total / max(1, count)


def test_all_11_pages_light_dark_and_phase2_to_5_interactions(
    qtbot, app_ctx: AppContext
) -> None:
    outline_id = app_ctx.demo_service.seed_physiology_demo(app_ctx.workspace_id)
    rows, _ = app_ctx.outline_service.get_outline_questions(outline_id)
    mm_id = rows[0].mindmap_id
    assert mm_id is not None

    win = StudyMapMainWindow(app_ctx, QIcon())
    qtbot.addWidget(win)
    win.resize(1200, 760)
    win.show()
    qtbot.wait(35)

    # Navigate across ALL 11 pages and verify Light/Dark luminance on new pages
    pages_to_visit = [
        win.dashboard_page,
        win.subjects_page,
        win.outlines_page,
        win.mindmap_page,
        win.library_page,
        win.documents_page,
        win.study_center_page,
        win.flashcards_page,
        win.quiz_page,
        win.planner_analytics_page,
        win.settings_page,
    ]
    for page in pages_to_visit:
        win.switchTo(page)
        qtbot.wait(15)

    win.apply_theme("light", persist=True)
    for page in (win.documents_page, win.flashcards_page, win.planner_analytics_page):
        win.switchTo(page)
        qtbot.wait(20)
        assert _avg_luma(page) > 180.0

    win.apply_theme("dark", persist=True)
    for page in (win.documents_page, win.flashcards_page, win.planner_analytics_page):
        win.switchTo(page)
        qtbot.wait(20)
        assert _avg_luma(page) < 75.0

    # Study Center: Hide/Reveal mode & Reveal Next
    win.switchTo(win.study_center_page)
    qtbot.wait(20)
    win.study_center_page._hide_children_nodes()
    assert len(win.study_center_page._masked_ids) >= 5
    before_mask = len(win.study_center_page._masked_ids)
    win.study_center_page._reveal_next_node()
    assert len(win.study_center_page._masked_ids) == before_mask - 1

    # Flashcards: Auto-generate & Flip
    win.switchTo(win.flashcards_page)
    app_ctx.flashcard_service.generate_from_mindmap(app_ctx.workspace_id, mm_id)
    win.flashcards_page.refresh_cards()
    assert len(win.flashcards_page._cards) >= 5
    win.flashcards_page._flip_card()
    assert win.flashcards_page._flipped is True

    # Export Studio Dialog: live preview renders non-null pixmap
    exp_dlg = ExportStudioDialog(app_ctx, mm_id, parent=win)
    qtbot.addWidget(exp_dlg)
    assert exp_dlg.preview_lbl.pixmap() is not None
    assert not exp_dlg.preview_lbl.pixmap().isNull()

    # AI Studio Dialog: prompt generation & JSON validation + tree preview
    ai_dlg = AIStudioDialog(
        app_ctx,
        win,
        initial_topic="Trao đổi khí",
        initial_source_text="Khuếch tán qua màng phế nang mao mạch.",
    )
    qtbot.addWidget(ai_dlg)
    assert "Trao đổi khí" in ai_dlg.prompt_preview.toPlainText()
    ai_dlg.json_edit.setPlainText(
        json.dumps(
            {
                "schema_version": "1.0",
                "title": "Trao đổi khí",
                "root": {
                    "id": "r",
                    "title": "Trao đổi khí",
                    "children": [{"id": "c1", "title": "Định luật Fick", "children": []}],
                },
            },
            ensure_ascii=False,
        )
    )
    ai_dlg._validate_and_preview()
    assert ai_dlg.confirm_import_btn.isEnabled() is True
    assert ai_dlg.preview_tree.topLevelItemCount() == 1

    win.cleanup()
    win.close()
