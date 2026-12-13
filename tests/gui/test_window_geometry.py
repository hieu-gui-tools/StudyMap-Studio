"""GUI tests for window centering, move/save/reopen zero drift, offscreen guard & maximized."""

from __future__ import annotations

from PySide6.QtCore import QRect
from PySide6.QtGui import QIcon, QScreen

from study_map_studio.ui.context import AppContext
from study_map_studio.ui.windows.main_window import StudyMapMainWindow

MOCK_SCREEN_AVAIL = QRect(47, 0, 1919, 1106)


def test_window_geometry_4_scenarios(qtbot, monkeypatch, app_ctx: AppContext) -> None:
    monkeypatch.setattr(QScreen, "availableGeometry", lambda _self: QRect(MOCK_SCREEN_AVAIL))

    # 1. First launch (window_x=None, window_y=None) -> centered within <= 2px
    win1 = StudyMapMainWindow(app_ctx, QIcon())
    qtbot.addWidget(win1)
    win1.show_on_startup()
    qtbot.wait(30)

    expected_cx = MOCK_SCREEN_AVAIL.x() + MOCK_SCREEN_AVAIL.width() // 2
    expected_cy = MOCK_SCREEN_AVAIL.y() + MOCK_SCREEN_AVAIL.height() // 2
    actual_cx = win1.x() + win1.width() // 2
    actual_cy = win1.y() + win1.height() // 2
    assert abs(actual_cx - expected_cx) <= 2
    assert abs(actual_cy - expected_cy) <= 2

    # 2. Move -> Save -> Reopen -> zero drift
    win1.move(210, 115)
    win1.resize(1240, 760)
    qtbot.wait(25)
    win1.save_window_geometry(persist=True)
    win1.cleanup()
    win1.close()

    assert app_ctx.config.get("window_x") == 210
    assert app_ctx.config.get("window_y") == 115
    assert app_ctx.config.get("window_width") == 1240
    assert app_ctx.config.get("window_height") == 760

    win2 = StudyMapMainWindow(app_ctx, QIcon())
    qtbot.addWidget(win2)
    win2.show_on_startup()
    qtbot.wait(30)
    assert win2.x() == 210
    assert win2.y() == 115
    assert win2.width() == 1240
    assert win2.height() == 760
    win2.cleanup()
    win2.close()

    # 3. Off-screen saved coordinates (99999, 99999) -> falls back to center
    app_ctx.config.update({"window_x": 99999, "window_y": 99999}, persist=True)
    win3 = StudyMapMainWindow(app_ctx, QIcon())
    qtbot.addWidget(win3)
    win3.show_on_startup()
    qtbot.wait(30)
    assert abs((win3.x() + win3.width() // 2) - expected_cx) <= 2
    assert abs((win3.y() + win3.height() // 2) - expected_cy) <= 2
    win3.cleanup()
    win3.close()

    # 4. Maximized flag preserved
    app_ctx.config.update({"window_maximized": True}, persist=True)
    win4 = StudyMapMainWindow(app_ctx, QIcon())
    qtbot.addWidget(win4)
    assert win4._start_maximized is True
    win4.cleanup()
    win4.close()
