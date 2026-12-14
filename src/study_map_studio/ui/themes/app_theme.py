"""4-layer Light & Dark Mode theme engine for PySide6 + PySide6-Fluent-Widgets."""

from __future__ import annotations

import qfluentwidgets  # noqa: F401  # Registers :/qfluentwidgets/images/check_box/Accept_*.svg
from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QPalette
from PySide6.QtWidgets import QApplication
from qfluentwidgets import Theme, setTheme

LIGHT_PAGE_BG = "#EDF2F7"
DARK_PAGE_BG = "#14181F"


def normalize_theme_name(theme_name: str | None) -> str:
    return "dark" if str(theme_name or "").lower() == "dark" else "light"


def build_app_palette(theme_name: str) -> QPalette:
    """Build high-contrast QPalette including QPalette.ColorRole.Accent & Disabled states."""
    is_dark = normalize_theme_name(theme_name) == "dark"
    palette = QPalette()

    if is_dark:
        win = QColor("#14181F")
        base = QColor("#1E242E")
        alt = QColor("#242B37")
        text = QColor("#E6EDF5")
        muted = QColor("#7D8CA1")
        btn = QColor("#242B37")
        accent = QColor("#38BDF8")
        highlight_text = QColor("#0B111A")
        tooltip_bg = QColor("#262E3B")
    else:
        win = QColor("#EDF2F7")
        base = QColor("#FFFFFF")
        alt = QColor("#F8FAFC")
        text = QColor("#1A2433")
        muted = QColor("#64748B")
        btn = QColor("#FFFFFF")
        accent = QColor("#0B6E8C")
        highlight_text = QColor("#FFFFFF")
        tooltip_bg = QColor("#1E293B")

    palette.setColor(QPalette.ColorRole.Window, win)
    palette.setColor(QPalette.ColorRole.WindowText, text)
    palette.setColor(QPalette.ColorRole.Base, base)
    palette.setColor(QPalette.ColorRole.AlternateBase, alt)
    palette.setColor(QPalette.ColorRole.Text, text)
    palette.setColor(QPalette.ColorRole.Button, btn)
    palette.setColor(QPalette.ColorRole.ButtonText, text)
    palette.setColor(QPalette.ColorRole.Link, accent)
    palette.setColor(QPalette.ColorRole.Highlight, accent)
    palette.setColor(QPalette.ColorRole.HighlightedText, highlight_text)
    palette.setColor(QPalette.ColorRole.PlaceholderText, muted)
    palette.setColor(QPalette.ColorRole.ToolTipBase, tooltip_bg)
    palette.setColor(
        QPalette.ColorRole.ToolTipText, QColor("#F8FAFC") if not is_dark else text
    )
    if hasattr(QPalette.ColorRole, "Accent"):
        palette.setColor(QPalette.ColorRole.Accent, accent)

    palette.setColor(QPalette.ColorGroup.Disabled, QPalette.ColorRole.WindowText, muted)
    palette.setColor(QPalette.ColorGroup.Disabled, QPalette.ColorRole.Text, muted)
    palette.setColor(QPalette.ColorGroup.Disabled, QPalette.ColorRole.ButtonText, muted)
    return palette


def _radio_and_checkbox_qss(is_dark: bool) -> str:
    if is_dark:
        return """
        QRadioButton {
            color: #E6EDF5;
            background-color: transparent;
            spacing: 8px;
            padding: 4px 10px;
            border-radius: 6px;
        }
        QRadioButton:hover { background-color: #202A38; }
        QRadioButton:checked { background-color: #12384A; color: #7DD3FC; font-weight: 600; }
        QRadioButton:disabled { color: #64748B; }
        QRadioButton::indicator {
            width: 14px;
            height: 14px;
            border-radius: 9px;
            border: 2px solid #64748B;
            background-color: #1E242E;
        }
        QRadioButton::indicator:hover { border-color: #38BDF8; }
        QRadioButton::indicator:checked {
            width: 8px;
            height: 8px;
            border-radius: 9px;
            border: 5px solid #38BDF8;
            background-color: #0F172A;
        }
        QRadioButton::indicator:disabled { border-color: #475569; background-color: #1A2029; }

        QCheckBox {
            color: #E6EDF5;
            background-color: transparent;
            spacing: 8px;
            padding: 3px 4px;
        }
        QCheckBox:disabled { color: #64748B; }
        QCheckBox::indicator {
            width: 16px;
            height: 16px;
            border-radius: 4px;
            border: 2px solid #64748B;
            background-color: #1E242E;
        }
        QCheckBox::indicator:hover { border-color: #38BDF8; }
        QCheckBox::indicator:checked {
            border: 2px solid #38BDF8;
            background-color: #38BDF8;
            image: url(:/qfluentwidgets/images/check_box/Accept_black.svg);
        }
        QCheckBox::indicator:disabled { border-color: #475569; background-color: #1A2029; }
        """
    return """
    QRadioButton {
        color: #1A2433;
        background-color: transparent;
        spacing: 8px;
        padding: 4px 10px;
        border-radius: 6px;
    }
    QRadioButton:hover { background-color: #EEF5FB; }
    QRadioButton:checked { background-color: #E3F3FA; color: #0B5E78; font-weight: 600; }
    QRadioButton:disabled { color: #94A3B8; }
    QRadioButton::indicator {
        width: 14px;
        height: 14px;
        border-radius: 9px;
        border: 2px solid #64748B;
        background-color: #FFFFFF;
    }
    QRadioButton::indicator:hover { border-color: #0B6E8C; }
    QRadioButton::indicator:checked {
        width: 8px;
        height: 8px;
        border-radius: 9px;
        border: 5px solid #0B6E8C;
        background-color: #FFFFFF;
    }
    QRadioButton::indicator:disabled { border-color: #CBD5E1; background-color: #F1F5F9; }

    QCheckBox {
        color: #1A2433;
        background-color: transparent;
        spacing: 8px;
        padding: 3px 4px;
    }
    QCheckBox:disabled { color: #94A3B8; }
    QCheckBox::indicator {
        width: 16px;
        height: 16px;
        border-radius: 4px;
        border: 2px solid #64748B;
        background-color: #FFFFFF;
    }
    QCheckBox::indicator:hover { border-color: #0B6E8C; }
    QCheckBox::indicator:checked {
        border: 2px solid #0B6E8C;
        background-color: #0B6E8C;
        image: url(:/qfluentwidgets/images/check_box/Accept_white.svg);
    }
    QCheckBox::indicator:disabled { border-color: #CBD5E1; background-color: #F1F5F9; }
    """


def _scrollbar_qss(is_dark: bool) -> str:
    if is_dark:
        return """
        QScrollBar:vertical { background: #181D26; width: 10px; margin: 0; border-radius: 5px; }
        QScrollBar::handle:vertical { background: #3A4659; min-height: 28px; border-radius: 5px; }
        QScrollBar::handle:vertical:hover { background: #4F5F78; }
        QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0px; }
        QScrollBar:horizontal { background: #181D26; height: 10px; margin: 0; border-radius: 5px; }
        QScrollBar::handle:horizontal { background: #3A4659; min-width: 28px; border-radius: 5px; }
        QScrollBar::handle:horizontal:hover { background: #4F5F78; }
        QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal { width: 0px; }
        """
    return """
    QScrollBar:vertical { background: #EDF2F7; width: 10px; margin: 0; border-radius: 5px; }
    QScrollBar::handle:vertical { background: #CBD5E1; min-height: 28px; border-radius: 5px; }
    QScrollBar::handle:vertical:hover { background: #94A3B8; }
    QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0px; }
    QScrollBar:horizontal { background: #EDF2F7; height: 10px; margin: 0; border-radius: 5px; }
    QScrollBar::handle:horizontal { background: #CBD5E1; min-width: 28px; border-radius: 5px; }
    QScrollBar::handle:horizontal:hover { background: #94A3B8; }
    QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal { width: 0px; }
    """


def get_dialog_stylesheet(theme_name: str) -> str:
    """Scoped QSS applied to QApplication for QDialog, QMessageBox, QMenu, and QToolTip."""
    is_dark = normalize_theme_name(theme_name) == "dark"
    rc = _radio_and_checkbox_qss(is_dark)
    if is_dark:
        return f"""
        QDialog, QMessageBox {{
            background-color: #1A202A;
            color: #E6EDF5;
        }}
        QDialog QLabel, QMessageBox QLabel {{
            color: #E6EDF5;
            background-color: transparent;
        }}
        QDialog QLineEdit, QDialog QPlainTextEdit, QDialog QTextEdit,
        QDialog QComboBox, QDialog QSpinBox {{
            background-color: #14181F;
            color: #E6EDF5;
            border: 1px solid #334155;
            border-radius: 6px;
            padding: 6px 10px;
        }}
        QDialog QComboBox QAbstractItemView {{
            background-color: #1E242E;
            color: #E6EDF5;
            selection-background-color: #0B6E8C;
            selection-color: #FFFFFF;
            border: 1px solid #334155;
        }}
        QDialog QListWidget, QDialog QTableWidget {{
            background-color: #14181F;
            color: #E6EDF5;
            border: 1px solid #2F3947;
            border-radius: 8px;
        }}
        QDialog QListWidget::item:selected, QDialog QListWidget::item:selected:!active {{
            background-color: #12384A;
            color: #7DD3FC;
        }}
        QDialog QPushButton, QMessageBox QPushButton {{
            background-color: #242B37;
            color: #E6EDF5;
            border: 1px solid #364152;
            border-radius: 7px;
            padding: 6px 14px;
            min-height: 28px;
            font-weight: 600;
        }}
        QDialog QPushButton:hover, QMessageBox QPushButton:hover {{
            background-color: #2E3746;
            border-color: #4B5B73;
        }}
        QDialog QPushButton#primaryBtn, QMessageBox QPushButton#primaryBtn {{
            background-color: #0B6E8C;
            color: #FFFFFF;
            border: 1px solid #38BDF8;
        }}
        QDialog QPushButton#primaryBtn:hover {{ background-color: #0E84A8; }}
        QDialog QPushButton#dangerBtn {{
            background-color: #991B1B;
            color: #FEE2E2;
            border: 1px solid #EF4444;
        }}
        QMenu {{
            background-color: #1E242E;
            color: #E6EDF5;
            border: 1px solid #334155;
            border-radius: 8px;
            padding: 4px;
        }}
        QMenu::item {{ padding: 6px 16px; border-radius: 5px; }}
        QMenu::item:selected {{ background-color: #12384A; color: #7DD3FC; }}
        QMenu::separator {{ height: 1px; background: #2F3947; margin: 4px 8px; }}
        QToolTip {{
            background-color: #242B37;
            color: #F8FAFC;
            border: 1px solid #3B495E;
            border-radius: 6px;
            padding: 5px 8px;
        }}
        {rc}
        """
    return f"""
    QDialog, QMessageBox {{
        background-color: #F8FAFC;
        color: #1A2433;
    }}
    QDialog QLabel, QMessageBox QLabel {{
        color: #1A2433;
        background-color: transparent;
    }}
    QDialog QLineEdit, QDialog QPlainTextEdit, QDialog QTextEdit,
    QDialog QComboBox, QDialog QSpinBox {{
        background-color: #FFFFFF;
        color: #1A2433;
        border: 1px solid #CBD5E1;
        border-radius: 6px;
        padding: 6px 10px;
    }}
    QDialog QComboBox QAbstractItemView {{
        background-color: #FFFFFF;
        color: #1A2433;
        selection-background-color: #E3F3FA;
        selection-color: #0B5E78;
        border: 1px solid #CBD5E1;
    }}
    QDialog QListWidget, QDialog QTableWidget {{
        background-color: #FFFFFF;
        color: #1A2433;
        border: 1px solid #D8E1EC;
        border-radius: 8px;
    }}
    QDialog QListWidget::item:selected, QDialog QListWidget::item:selected:!active {{
        background-color: #E3F3FA;
        color: #0B5E78;
    }}
    QDialog QPushButton, QMessageBox QPushButton {{
        background-color: #FFFFFF;
        color: #1A2433;
        border: 1px solid #CBD5E1;
        border-radius: 7px;
        padding: 6px 14px;
        min-height: 28px;
        font-weight: 600;
    }}
    QDialog QPushButton:hover, QMessageBox QPushButton:hover {{
        background-color: #F1F5F9;
        border-color: #94A3B8;
    }}
    QDialog QPushButton#primaryBtn, QMessageBox QPushButton#primaryBtn {{
        background-color: #0B6E8C;
        color: #FFFFFF;
        border: 1px solid #095870;
    }}
    QDialog QPushButton#primaryBtn:hover {{ background-color: #0D80A3; }}
    QDialog QPushButton#dangerBtn {{
        background-color: #DC2626;
        color: #FFFFFF;
        border: 1px solid #B91C1C;
    }}
    QMenu {{
        background-color: #FFFFFF;
        color: #1A2433;
        border: 1px solid #CBD5E1;
        border-radius: 8px;
        padding: 4px;
    }}
    QMenu::item {{ padding: 6px 16px; border-radius: 5px; }}
    QMenu::item:selected {{ background-color: #E3F3FA; color: #0B5E78; }}
    QMenu::separator {{ height: 1px; background: #E2E8F0; margin: 4px 8px; }}
    QToolTip {{
        background-color: #1E293B;
        color: #F8FAFC;
        border: 1px solid #334155;
        border-radius: 6px;
        padding: 5px 8px;
    }}
    {rc}
    """


def get_page_stylesheet(theme_name: str) -> str:
    """Comprehensive QSS applied directly to each page (with WA_StyledBackground=True)."""
    is_dark = normalize_theme_name(theme_name) == "dark"
    rc = _radio_and_checkbox_qss(is_dark)
    sb = _scrollbar_qss(is_dark)

    if is_dark:
        bg = DARK_PAGE_BG
        card = "#1E242E"
        alt = "#242B37"
        border = "#2F3947"
        text = "#E6EDF5"
        muted = "#9AA8BC"
        accent = "#38BDF8"
        accent_bg = "#0B6E8C"
        sel_bg = "#12384A"
        sel_fg = "#7DD3FC"
        hover_bg = "#252E3D"
        input_bg = "#151A22"
        btn_bg = "#242B37"
        btn_border = "#364152"
        btn_hover = "#2D3645"
        btn_pressed = "#1C222C"
        dis_bg = "#1A2029"
        dis_fg = "#5E6D82"
    else:
        bg = LIGHT_PAGE_BG
        card = "#FFFFFF"
        alt = "#F8FAFC"
        border = "#D8E1EC"
        text = "#1A2433"
        muted = "#526074"
        accent = "#0B6E8C"
        accent_bg = "#0B6E8C"
        sel_bg = "#E3F3FA"
        sel_fg = "#0B5E78"
        hover_bg = "#EEF5FB"
        input_bg = "#FFFFFF"
        btn_bg = "#FFFFFF"
        btn_border = "#CBD5E1"
        btn_hover = "#F1F5F9"
        btn_pressed = "#E2E8F0"
        dis_bg = "#F1F5F9"
        dis_fg = "#94A3B8"

    return f"""
    QWidget {{
        color: {text};
        font-family: "Segoe UI", "Aptos", Arial, sans-serif;
        font-size: 13px;
    }}
    QWidget#dashboardPage, QWidget#subjectsPage, QWidget#outlinesPage,
    QWidget#mindmapPage, QWidget#libraryPage, QWidget#settingsPage,
    QWidget#documentsPage, QWidget#studyCenterPage, QWidget#flashcardsPage,
    QWidget#quizPage, QWidget#plannerAnalyticsPage {{
        background-color: {bg};
    }}
    QLabel {{
        background-color: transparent;
        color: {text};
    }}
    QLabel#pageTitle {{
        font-size: 21px;
        font-weight: 700;
        color: {text};
    }}
    QLabel#sectionTitle {{
        font-size: 15px;
        font-weight: 700;
        color: {text};
    }}
    QLabel#mutedLabel {{
        color: {muted};
        font-size: 12px;
    }}
    QLabel#statValue {{
        font-size: 24px;
        font-weight: 700;
        color: {accent};
    }}
    QLabel#badgePill {{
        background-color: {sel_bg};
        color: {sel_fg};
        border-radius: 10px;
        padding: 3px 10px;
        font-size: 11.5px;
        font-weight: 600;
    }}
    QFrame#SectionCard, QFrame#StatCard, QFrame#HeaderBar {{
        background-color: {card};
        border: 1px solid {border};
        border-radius: 12px;
    }}
    QFrame#SubCard {{
        background-color: {alt};
        border: 1px solid {border};
        border-radius: 10px;
    }}
    QScrollArea {{
        background-color: transparent;
        border: none;
    }}
    QScrollArea > QWidget > QWidget {{
        background-color: transparent;
    }}
    QGroupBox {{
        border: 1px solid {border};
        border-radius: 10px;
        margin-top: 10px;
        padding-top: 18px;
        font-weight: 600;
    }}
    QGroupBox::title {{
        subcontrol-origin: margin;
        left: 12px;
        padding: 0 6px;
        background-color: {bg};
        color: {text};
    }}
    QFrame#SectionCard QGroupBox::title {{
        background-color: {card};
    }}
    QLineEdit, QPlainTextEdit, QTextEdit, QSpinBox, QComboBox {{
        background-color: {input_bg};
        color: {text};
        border: 1px solid {btn_border};
        border-radius: 7px;
        padding: 6px 10px;
        selection-background-color: {accent};
    }}
    QLineEdit:focus, QPlainTextEdit:focus, QTextEdit:focus, QComboBox:focus {{
        border: 1.5px solid {accent};
    }}
    QComboBox QAbstractItemView {{
        background-color: {card};
        color: {text};
        border: 1px solid {border};
        selection-background-color: {sel_bg};
        selection-color: {sel_fg};
    }}
    QListWidget, QTreeWidget, QTableWidget {{
        background-color: {card};
        alternate-background-color: {alt};
        color: {text};
        border: 1px solid {border};
        border-radius: 9px;
        gridline-color: {border};
        outline: 0;
    }}
    QListWidget::item, QTreeWidget::item {{
        padding: 7px 10px;
        border-radius: 6px;
    }}
    QListWidget::item:hover:!selected, QTreeWidget::item:hover:!selected {{
        background-color: {hover_bg};
    }}
    QListWidget::item:selected, QListWidget::item:selected:!active,
    QTreeWidget::item:selected, QTreeWidget::item:selected:!active {{
        background-color: {sel_bg};
        color: {sel_fg};
        font-weight: 600;
    }}
    QHeaderView::section, QTableCornerButton::section {{
        background-color: {alt};
        color: {text};
        border: none;
        border-bottom: 1px solid {border};
        border-right: 1px solid {border};
        padding: 7px 10px;
        font-weight: 600;
    }}
    QTabWidget::pane {{
        background-color: {card};
        border: 1px solid {border};
        border-radius: 10px;
        top: -1px;
    }}
    QTabBar::tab {{
        background-color: {alt};
        color: {muted};
        border: 1px solid {border};
        padding: 7px 14px;
        border-top-left-radius: 8px;
        border-top-right-radius: 8px;
        margin-right: 3px;
    }}
    QTabBar::tab:selected {{
        background-color: {card};
        color: {sel_fg};
        font-weight: 600;
        border-bottom-color: {card};
    }}
    QTabBar::tab:hover:!selected {{
        background-color: {hover_bg};
        color: {text};
    }}
    QProgressBar {{
        background-color: {alt};
        border: 1px solid {border};
        border-radius: 5px;
        text-align: center;
        height: 10px;
    }}
    QProgressBar::chunk {{
        background-color: {accent};
        border-radius: 4px;
    }}
    QSplitter::handle {{
        background-color: {border};
        width: 2px;
        height: 2px;
    }}
    QPushButton {{
        background-color: {btn_bg};
        color: {text};
        border: 1px solid {btn_border};
        border-radius: 8px;
        padding: 6px 12px;
        min-height: 30px;
        font-weight: 600;
    }}
    QPushButton:hover {{
        background-color: {btn_hover};
        border-color: {accent};
    }}
    QPushButton:pressed {{
        background-color: {btn_pressed};
    }}
    QPushButton:disabled {{
        background-color: {dis_bg};
        color: {dis_fg};
        border-color: {border};
    }}
    QPushButton:checked {{
        background-color: {sel_bg};
        color: {sel_fg};
        border-color: {accent};
    }}
    QPushButton[compactIcon="true"] {{
        padding: 3px 6px;
        min-height: 28px;
        min-width: 30px;
        font-size: 13.5px;
        border-radius: 7px;
    }}
    QFrame#ToolbarSep {{
        background-color: {border};
        max-width: 1px;
        min-width: 1px;
        margin: 4px 2px;
    }}
    QPushButton#primaryBtn {{
        background-color: {accent_bg};
        color: #FFFFFF;
        border: 1px solid {accent};
    }}
    QPushButton#primaryBtn:hover {{ background-color: #0E84A8; }}
    QPushButton#primaryBtn:pressed {{ background-color: #08566E; }}
    QPushButton#primaryBtn:disabled {{
        background-color: {dis_bg};
        color: {dis_fg};
        border-color: {border};
    }}
    QPushButton#successBtn {{
        background-color: #15803D;
        color: #FFFFFF;
        border: 1px solid #16A34A;
    }}
    QPushButton#successBtn:hover {{ background-color: #166534; }}
    QPushButton#successBtn:pressed {{ background-color: #14532D; }}
    QPushButton#successBtn:disabled {{
        background-color: {dis_bg};
        color: {dis_fg};
        border-color: {border};
    }}
    QPushButton#warningBtn {{
        background-color: #D97706;
        color: #FFFFFF;
        border: 1px solid #F59E0B;
    }}
    QPushButton#warningBtn:hover {{ background-color: #B45309; }}
    QPushButton#warningBtn:disabled {{
        background-color: {dis_bg};
        color: {dis_fg};
        border-color: {border};
    }}
    QPushButton#dangerBtn {{
        background-color: #DC2626;
        color: #FFFFFF;
        border: 1px solid #EF4444;
    }}
    QPushButton#dangerBtn:hover {{ background-color: #B91C1C; }}
    QPushButton#dangerBtn:pressed {{ background-color: #991B1B; }}
    QPushButton#dangerBtn:disabled {{
        background-color: {dis_bg};
        color: {dis_fg};
        border-color: {border};
    }}
    {rc}
    {sb}
    """


def apply_early_theme(app: QApplication, theme_name: str) -> None:
    """Apply Qt colorScheme, palette, scoped dialog QSS, and Fluent theme BEFORE UI creation."""
    normalized = normalize_theme_name(theme_name)
    is_dark = normalized == "dark"
    style_hints = app.styleHints()
    if hasattr(style_hints, "setColorScheme"):
        try:
            style_hints.setColorScheme(
                Qt.ColorScheme.Dark if is_dark else Qt.ColorScheme.Light
            )
        except Exception:
            pass
    app.setPalette(build_app_palette(normalized))
    app.setStyleSheet(get_dialog_stylesheet(normalized))
    setTheme(Theme.DARK if is_dark else Theme.LIGHT, save=False)
