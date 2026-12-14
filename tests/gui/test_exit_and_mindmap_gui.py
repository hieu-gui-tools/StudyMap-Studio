"""GUI tests for [X] close behavior, 4-option Exit Dialog, and Mindmap Workspace interactions."""

from __future__ import annotations

from PySide6.QtCore import QTimer
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QApplication, QMessageBox

from study_map_studio.ui.context import AppContext
from study_map_studio.ui.windows.main_window import StudyMapMainWindow


def test_close_button_defaults_to_exit_and_4_option_dialog(qtbot, app_ctx: AppContext) -> None:
    win = StudyMapMainWindow(app_ctx, QIcon())
    qtbot.addWidget(win)
    win.show()
    qtbot.wait(25)

    # Verify minimize_to_tray_on_close defaults to False
    assert app_ctx.config.get("minimize_to_tray_on_close") is False

    # Verify 4-option Exit Dialog renders all 4 buttons and respects Cancel
    captured_buttons: list[str] = []

    def _inspect_and_cancel() -> None:
        modal = QApplication.activeModalWidget()
        if isinstance(modal, QMessageBox):
            captured_buttons.extend(btn.text() for btn in modal.buttons())
            cancel_btn = next(b for b in modal.buttons() if "Hủy" in b.text())
            cancel_btn.click()

    QTimer.singleShot(80, _inspect_and_cancel)
    win.confirm_and_quit()
    assert len(captured_buttons) == 4
    assert any("Thoát hẳn" in t for t in captured_buttons)
    assert any("Khởi động lại" in t for t in captured_buttons)
    assert any("Tray" in t for t in captured_buttons)
    assert any("Hủy" in t for t in captured_buttons)
    assert win.isVisible()

    # Verify [X] closeEvent accepts & cleans up by default
    win.close()
    assert win._cleaned_up is True


def test_mindmap_workspace_gui_progressive_levels_edit_and_search(
    qtbot, app_ctx: AppContext
) -> None:
    outline_id = app_ctx.demo_service.seed_physiology_demo(app_ctx.workspace_id)
    rows, _ = app_ctx.outline_service.get_outline_questions(outline_id)
    q1_mm_id = rows[0].mindmap_id
    assert q1_mm_id is not None

    win = StudyMapMainWindow(app_ctx, QIcon())
    qtbot.addWidget(win)
    win.show()
    win._open_mindmap(q1_mm_id)
    qtbot.wait(40)

    mm_page = win.mindmap_page
    ctrl = mm_page.controller
    scene = mm_page.scene
    assert len(ctrl.nodes) >= 10

    # Test progressive buttons
    mm_page.col_all_btn.click()
    qtbot.wait(20)
    assert len(scene.node_items) == 1

    mm_page.l1_btn.click()
    qtbot.wait(20)
    assert len(scene.node_items) == 4  # root + 3 main branches

    mm_page.exp_all_btn.click()
    qtbot.wait(20)
    assert len(scene.node_items) == len(ctrl.nodes)

    # Test adding a child via UI button + Undo + Redo
    before = len(ctrl.nodes)
    mm_page.add_child_btn.click()
    qtbot.wait(20)
    assert len(ctrl.nodes) == before + 1

    mm_page.undo_btn.click()
    qtbot.wait(20)
    assert len(ctrl.nodes) == before

    mm_page.redo_btn.click()
    qtbot.wait(20)
    assert len(ctrl.nodes) == before + 1

    # Test inline canvas search (Ctrl+F bar) reveals & highlights node
    mm_page.col_all_btn.click()
    mm_page.find_btn.setChecked(True)
    mm_page.find_input.setText("hoanh")
    qtbot.wait(25)
    assert "1/" in mm_page.find_count_lbl.text()
    assert len(scene.node_items) > 1  # ancestor path was revealed!

    # Verify compact symbol buttons & descriptive tooltips on Mindmap toolbar
    toolbar_icon_buttons = (
        mm_page.save_btn,
        mm_page.undo_btn,
        mm_page.redo_btn,
        mm_page.add_child_btn,
        mm_page.add_sib_btn,
        mm_page.del_btn,
        mm_page.col_all_btn,
        mm_page.l1_btn,
        mm_page.l2_btn,
        mm_page.l3_btn,
        mm_page.l4_btn,
        mm_page.exp_all_btn,
        mm_page.next_lvl_btn,
        mm_page.exp_branch_btn,
        mm_page.col_branch_btn,
        mm_page.auto_layout_btn,
        mm_page.fit_btn,
        mm_page.center_root_btn,
        mm_page.zoom_out_btn,
        mm_page.zoom_in_btn,
        mm_page.reset_zoom_btn,
        mm_page.find_btn,
        mm_page.minimap_btn,
        mm_page.history_btn,
        mm_page.theme_studio_btn,
        mm_page.ai_import_btn,
        mm_page.save_tpl_btn,
        mm_page.export_btn,
        mm_page.left_toggle_btn,
        mm_page.right_toggle_btn,
        mm_page.fullscreen_btn,
    )
    for btn in toolbar_icon_buttons:
        assert len(btn.text()) <= 3
        assert btn.toolTip().strip() != ""

    mm_page.save_current_mindmap()
    win.cleanup()
    win.close()
