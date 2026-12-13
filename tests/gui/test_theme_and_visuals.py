"""GUI tests for 4-layer Light/Dark Theme pixel luminance, config sync & QRadioButton contrast."""

from __future__ import annotations

from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QWidget

from study_map_studio.ui.context import AppContext
from study_map_studio.ui.windows.main_window import StudyMapMainWindow


def _avg_luma(widget: QWidget) -> float:
    img = widget.grab().toImage()
    total, count = 0.0, 0
    for y in range(0, img.height(), 12):
        for x in range(0, img.width(), 12):
            c = img.pixelColor(x, y)
            total += 0.299 * c.red() + 0.587 * c.green() + 0.114 * c.blue()
            count += 1
    return total / max(1, count)


def test_light_and_dark_theme_luminance_and_radio_indicator_contrast(
    qtbot, app_ctx: AppContext
) -> None:
    win = StudyMapMainWindow(app_ctx, QIcon())
    qtbot.addWidget(win)
    win.resize(1100, 720)
    win.show()
    qtbot.wait(30)

    # Light mode luminance > 180
    win.apply_theme("light", persist=True)
    qtbot.wait(30)
    assert _avg_luma(win.dashboard_page) > 180.0
    assert app_ctx.config.get("theme") == "light"
    assert win.settings_page.light_radio.isChecked()
    assert win.settings_page.theme_combo.currentData() == "light"

    # Toggle to Dark mode -> luminance < 75
    win.toggle_theme()
    qtbot.wait(30)
    assert _avg_luma(win.dashboard_page) < 75.0
    assert app_ctx.config.get("theme") == "dark"
    assert win.settings_page.dark_radio.isChecked()
    assert win.settings_page.theme_combo.currentData() == "dark"

    # Check QRadioButton:checked left indicator accent pixels in BOTH Light & Dark modes
    win.switchTo(win.settings_page)
    qtbot.wait(25)
    for theme_name, radio, accent_rgb in (
        ("light", win.settings_page.light_radio, (11, 110, 140)),
        ("dark", win.settings_page.dark_radio, (56, 189, 248)),
    ):
        win.apply_theme(theme_name, persist=True)
        qtbot.wait(25)
        assert radio.isChecked()
        img = radio.grab().toImage()
        hits = sum(
            1
            for y in range(img.height())
            for x in range(min(36, img.width()))
            if (
                abs(img.pixelColor(x, y).red() - accent_rgb[0])
                + abs(img.pixelColor(x, y).green() - accent_rgb[1])
                + abs(img.pixelColor(x, y).blue() - accent_rgb[2])
            )
            < 45
        )
        assert hits >= 25, f"Insufficient checked radio indicator pixels in {theme_name}: {hits}"

    win.cleanup()
    win.close()
