"""Fluent MainWindow with 4-layer theme sync, System Tray, 4-option Exit Dialog & Geometry."""

from __future__ import annotations

import os
import subprocess
import sys

from PySide6.QtCore import QPoint, QRect, Qt, QTimer
from PySide6.QtGui import (
    QAction,
    QCloseEvent,
    QColor,
    QGuiApplication,
    QIcon,
    QKeySequence,
    QMoveEvent,
    QResizeEvent,
    QShortcut,
)
from PySide6.QtWidgets import (
    QApplication,
    QMenu,
    QMessageBox,
    QSystemTrayIcon,
    QWidget,
)
from qfluentwidgets import (
    FluentIcon,
    FluentWindow,
    NavigationItemPosition,
    Theme,
    setTheme,
)

from study_map_studio.core.constants import APP_NAME
from study_map_studio.core.single_instance import SingleInstanceManager
from study_map_studio.services.search_service import SearchHit
from study_map_studio.ui.context import AppContext
from study_map_studio.ui.dialogs.ai_studio_dialog import AIStudioDialog
from study_map_studio.ui.dialogs.global_search_dialog import GlobalSearchDialog
from study_map_studio.ui.pages.dashboard_page import DashboardPage
from study_map_studio.ui.pages.document_library_page import DocumentLibraryPage
from study_map_studio.ui.pages.flashcards_page import FlashcardsPage
from study_map_studio.ui.pages.mindmap_library_page import MindmapLibraryPage
from study_map_studio.ui.pages.mindmap_page import MindmapWorkspacePage
from study_map_studio.ui.pages.outlines_page import OutlinesPage
from study_map_studio.ui.pages.planner_analytics_page import PlannerAnalyticsPage
from study_map_studio.ui.pages.quiz_center_page import QuizCenterPage
from study_map_studio.ui.pages.settings_page import SettingsPage
from study_map_studio.ui.pages.study_center_page import StudyCenterPage
from study_map_studio.ui.pages.subjects_page import SubjectsPage
from study_map_studio.ui.themes.app_theme import (
    DARK_PAGE_BG,
    LIGHT_PAGE_BG,
    build_app_palette,
    get_dialog_stylesheet,
    get_page_stylesheet,
    normalize_theme_name,
)


class StudyMapMainWindow(FluentWindow):
    """Primary FluentWindow for StudyMap Studio."""

    # Class-level defaults guard against WindowsFramelessWindow.__init__() resizeEvent/moveEvent
    _restoring_geometry: bool = True
    _start_maximized: bool = False
    _was_maximized_before_tray: bool = False
    _last_normal_geometry: QRect | None = None

    def __init__(
        self,
        ctx: AppContext,
        app_icon: QIcon,
        single_instance: SingleInstanceManager | None = None,
    ) -> None:
        self._restoring_geometry = True
        self._start_maximized = False
        self._was_maximized_before_tray = False
        self._last_normal_geometry = None
        self._force_quit = False
        self._cleaned_up = False
        self._ctx = ctx
        self._app_icon = app_icon
        self._single_instance = single_instance
        self._page_map: dict[str, QWidget] = {}

        super().__init__()

        self.setWindowTitle(APP_NAME)
        if not app_icon.isNull():
            self.setWindowIcon(app_icon)
        self.setMinimumSize(980, 620)

        # Disable OS-dependent Windows 11 Mica so Light & Dark Modes render cleanly
        self.setMicaEffectEnabled(False)
        self.setCustomBackgroundColor(QColor(LIGHT_PAGE_BG), QColor(DARK_PAGE_BG))

        self._init_pages()
        self._init_navigation()
        self._init_tray()
        self._init_shortcuts()
        self._wire_events()

        self.apply_theme(self._ctx.config.get("theme", "light"), persist=False)
        self.restore_window_geometry()
        self.refresh_all_pages()

    # --- Pages & Navigation ---
    def _init_pages(self) -> None:
        self.dashboard_page = DashboardPage(self._ctx, self)
        self.subjects_page = SubjectsPage(self._ctx, self)
        self.outlines_page = OutlinesPage(self._ctx, self)
        self.mindmap_page = MindmapWorkspacePage(self._ctx, self)
        self.library_page = MindmapLibraryPage(self._ctx, self)
        self.documents_page = DocumentLibraryPage(self._ctx, self)
        self.study_center_page = StudyCenterPage(self._ctx, self)
        self.flashcards_page = FlashcardsPage(self._ctx, self)
        self.quiz_page = QuizCenterPage(self._ctx, self)
        self.planner_analytics_page = PlannerAnalyticsPage(self._ctx, self)
        self.settings_page = SettingsPage(self._ctx, self)

        for key, page in (
            ("dashboardPage", self.dashboard_page),
            ("subjectsPage", self.subjects_page),
            ("outlinesPage", self.outlines_page),
            ("mindmapPage", self.mindmap_page),
            ("libraryPage", self.library_page),
            ("documentsPage", self.documents_page),
            ("studyCenterPage", self.study_center_page),
            ("flashcardsPage", self.flashcards_page),
            ("quizPage", self.quiz_page),
            ("plannerAnalyticsPage", self.planner_analytics_page),
            ("settingsPage", self.settings_page),
        ):
            page.setObjectName(key)
            page.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
            self._page_map[key] = page

    def _init_navigation(self) -> None:
        self.addSubInterface(
            self.dashboard_page, FluentIcon.HOME, "Tổng quan", NavigationItemPosition.TOP
        )
        self.addSubInterface(
            self.subjects_page, FluentIcon.BOOK_SHELF, "Môn học", NavigationItemPosition.TOP
        )
        self.addSubInterface(
            self.outlines_page, FluentIcon.DOCUMENT, "Bộ đề cương", NavigationItemPosition.TOP
        )
        self.addSubInterface(
            self.mindmap_page, FluentIcon.SHARE, "Mindmap Studio", NavigationItemPosition.TOP
        )
        self.addSubInterface(
            self.library_page, FluentIcon.FOLDER, "Thư viện Mindmap", NavigationItemPosition.TOP
        )
        self.addSubInterface(
            self.documents_page, FluentIcon.LIBRARY, "Kho tài liệu", NavigationItemPosition.TOP
        )
        self.addSubInterface(
            self.study_center_page, FluentIcon.EDUCATION, "Trung tâm Học tập", NavigationItemPosition.TOP
        )
        self.addSubInterface(
            self.flashcards_page, FluentIcon.TILES, "Flashcards", NavigationItemPosition.TOP
        )
        self.addSubInterface(
            self.quiz_page, FluentIcon.CHECKBOX, "Kiểm tra", NavigationItemPosition.TOP
        )
        self.addSubInterface(
            self.planner_analytics_page, FluentIcon.CALENDAR, "Kế hoạch && Thống kê", NavigationItemPosition.TOP
        )

        # Bottom utility items
        self.navigationInterface.addItem(
            routeKey="globalSearchAction",
            icon=FluentIcon.SEARCH,
            text="Tìm kiếm (Ctrl+K)",
            onClick=self.open_global_search,
            selectable=False,
            position=NavigationItemPosition.BOTTOM,
        )
        self.navigationInterface.addItem(
            routeKey="themeSwitchAction",
            icon=FluentIcon.CONSTRACT,
            text="🌗 Đổi Sáng / Tối",
            onClick=self.toggle_theme,
            selectable=False,
            position=NavigationItemPosition.BOTTOM,
        )
        self.navigationInterface.addItem(
            routeKey="minimizeTrayAction",
            icon=FluentIcon.MINIMIZE,
            text="⤓ Ẩn xuống Tray",
            onClick=self.hide_to_tray,
            selectable=False,
            position=NavigationItemPosition.BOTTOM,
        )
        self.addSubInterface(
            self.settings_page,
            FluentIcon.SETTING,
            "Cài đặt",
            NavigationItemPosition.BOTTOM,
        )
        self.navigationInterface.addItem(
            routeKey="quitAppAction",
            icon=FluentIcon.POWER_BUTTON,
            text="🛑 Thoát hẳn",
            onClick=self.confirm_and_quit,
            selectable=False,
            position=NavigationItemPosition.BOTTOM,
        )

        self.navigationInterface.setExpandWidth(220)
        self.switchTo(self.dashboard_page)

    def _init_tray(self) -> None:
        self.tray_icon = QSystemTrayIcon(self._app_icon, self)
        self.tray_icon.setToolTip(APP_NAME)
        tray_menu = QMenu(self)
        act_open = QAction("Mở StudyMap Studio", self)
        act_open.triggered.connect(self.restore_from_tray)
        act_hide = QAction("⤓ Ẩn xuống khay", self)
        act_hide.triggered.connect(self.hide_to_tray)
        act_restart = QAction("🔄 Khởi động lại", self)
        act_restart.triggered.connect(self.restart_application)
        act_quit = QAction("🛑 Thoát hẳn", self)
        act_quit.triggered.connect(self.quit_application)

        tray_menu.addAction(act_open)
        tray_menu.addAction(act_hide)
        tray_menu.addSeparator()
        tray_menu.addAction(act_restart)
        tray_menu.addAction(act_quit)
        self.tray_icon.setContextMenu(tray_menu)
        self.tray_icon.activated.connect(self._on_tray_activated)
        if QSystemTrayIcon.isSystemTrayAvailable():
            self.tray_icon.show()

    def _init_shortcuts(self) -> None:
        self._search_shortcut = QShortcut(QKeySequence("Ctrl+K"), self)
        self._search_shortcut.activated.connect(self.open_global_search)

    def _wire_events(self) -> None:
        bus = self._ctx.event_bus
        bus.subjects_changed.connect(self.refresh_all_pages)
        bus.outlines_changed.connect(self.refresh_all_pages)
        bus.questions_changed.connect(lambda _oid: self.refresh_all_pages())
        bus.mindmap_changed.connect(lambda _mid: self._on_mindmap_data_changed())
        bus.open_subject_requested.connect(self._open_subject)
        bus.open_outline_requested.connect(self._open_outline)
        bus.open_mindmap_requested.connect(self._open_mindmap)

        self.dashboard_page.open_search_requested.connect(self.open_global_search)
        self.dashboard_page.create_subject_requested.connect(self._quick_create_subject)
        self.dashboard_page.create_outline_requested.connect(self._quick_create_outline)
        self.dashboard_page.create_mindmap_requested.connect(self._quick_create_mindmap)
        self.dashboard_page.import_document_requested.connect(
            lambda: self.switchTo(self.documents_page)
        )
        self.dashboard_page.open_ai_prompt_requested.connect(self._open_quick_ai_studio)
        self.dashboard_page.start_study_requested.connect(
            lambda: self.switchTo(self.study_center_page)
        )
        self.dashboard_page.seed_demo_requested.connect(self._seed_demo_data)

        self.subjects_page.open_search_requested.connect(self.open_global_search)
        self.outlines_page.open_search_requested.connect(self.open_global_search)
        self.library_page.open_search_requested.connect(self.open_global_search)
        self.documents_page.open_search_requested.connect(self.open_global_search)
        self.study_center_page.open_search_requested.connect(self.open_global_search)
        self.flashcards_page.open_search_requested.connect(self.open_global_search)
        self.quiz_page.open_search_requested.connect(self.open_global_search)
        self.planner_analytics_page.open_search_requested.connect(self.open_global_search)

        self.mindmap_page.fullscreen_toggled.connect(self._on_mindmap_fullscreen)

        self.settings_page.open_search_requested.connect(self.open_global_search)
        self.settings_page.theme_changed_requested.connect(
            lambda t: self.apply_theme(t, persist=True)
        )
        self.settings_page.seed_demo_requested.connect(self._seed_demo_data)
        self.settings_page.database_restored.connect(self.refresh_all_pages)
        self.settings_page.workspace_switched.connect(self._switch_workspace)

    # --- Theme System (4-layer sync) ---
    def apply_theme(self, theme_name: str, *, persist: bool = True) -> None:
        normalized = normalize_theme_name(theme_name)
        is_dark = normalized == "dark"

        app = QApplication.instance()
        if isinstance(app, QApplication):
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
        self.setBackgroundColor(QColor(DARK_PAGE_BG) if is_dark else QColor(LIGHT_PAGE_BG))

        page_qss = get_page_stylesheet(normalized)
        for page in self._page_map.values():
            page.setStyleSheet(page_qss)
            page.update()

        if persist:
            self._ctx.config.set("theme", normalized, persist=True)
        self.settings_page.sync_from_config()
        self.planner_analytics_page._refresh_chart()
        self.study_center_page.refresh_theme()
        self.update()

    def toggle_theme(self) -> None:
        cur = normalize_theme_name(self._ctx.config.get("theme", "light"))
        self.apply_theme("dark" if cur == "light" else "light", persist=True)

    # --- Navigation & Data Refresh ---
    def refresh_all_pages(self) -> None:
        self.dashboard_page.refresh_data()
        self.subjects_page.refresh_data()
        self.outlines_page.refresh_data()
        self.library_page.refresh_data()
        self.documents_page.refresh_data()
        self.study_center_page.refresh_data()
        self.flashcards_page.refresh_data()
        self.quiz_page.refresh_data()
        self.planner_analytics_page.refresh_data()
        self.mindmap_page.refresh_mindmap_list()
        self.settings_page.sync_from_config()

    def _on_mindmap_data_changed(self) -> None:
        self.dashboard_page.refresh_data()
        self.library_page.refresh_data()
        self.outlines_page.refresh_data()
        self.study_center_page.refresh_data()
        self.quiz_page.refresh_data()
        self.mindmap_page.refresh_mindmap_list()
        self.settings_page.sync_from_config()

    def _open_subject(self, subject_id: str) -> None:
        self.subjects_page.select_subject(subject_id)
        self.switchTo(self.subjects_page)

    def _open_outline(self, outline_set_id: str, question_id: str = "") -> None:
        self.outlines_page.open_target(outline_set_id, question_id)
        self.switchTo(self.outlines_page)

    def _open_mindmap(self, mindmap_id: str) -> None:
        self.mindmap_page.load_mindmap(mindmap_id)
        self.switchTo(self.mindmap_page)

    def _quick_create_subject(self) -> None:
        self.switchTo(self.subjects_page)
        self.subjects_page.create_subject_dialog()

    def _quick_create_outline(self) -> None:
        self.switchTo(self.outlines_page)
        self.outlines_page.create_outline_dialog()

    def _quick_create_mindmap(self) -> None:
        self.switchTo(self.mindmap_page)
        self.mindmap_page.create_new_mindmap_dialog()

    def _open_quick_ai_studio(self) -> None:
        dlg = AIStudioDialog(self._ctx, self, start_tab=0)
        if dlg.exec() == AIStudioDialog.DialogCode.Accepted and dlg.imported_mindmap_id:
            self._open_mindmap(dlg.imported_mindmap_id)

    def _switch_workspace(self, workspace_id: str) -> None:
        self.mindmap_page.flush_save()
        self._ctx.workspace_id = workspace_id
        self._ctx.config.set("active_workspace_id", workspace_id, persist=True)
        self.mindmap_page.controller.mindmap_id = ""
        self.mindmap_page.controller.root_id = ""
        self.mindmap_page.controller.nodes.clear()
        self.mindmap_page._update_empty_state()
        self.refresh_all_pages()

    def _seed_demo_data(self) -> None:
        outline_id = self._ctx.demo_service.seed_physiology_demo(self._ctx.workspace_id)
        self.refresh_all_pages()
        self._open_outline(outline_id)
        QMessageBox.information(
            self,
            "Đã nạp dữ liệu mẫu",
            "Đã tạo môn Sinh lý học với Bộ đề cương 20 câu và Mindmap 4 tầng mẫu.",
        )

    def _on_mindmap_fullscreen(self, enabled: bool) -> None:
        self.navigationInterface.setVisible(not enabled)

    def open_global_search(self) -> None:
        dlg = GlobalSearchDialog(self._ctx.search_service, self._ctx.workspace_id, self)
        dlg.hit_activated.connect(self._navigate_to_search_hit)
        dlg.exec()

    def _navigate_to_search_hit(self, hit: SearchHit) -> None:
        if hit.entity_type == "subject":
            self._open_subject(hit.entity_id)
        elif hit.entity_type in ("course", "topic") and hit.parent_id:
            self._open_subject(hit.parent_id)
        elif hit.entity_type == "outline":
            self._open_outline(hit.entity_id)
        elif hit.entity_type == "question" and hit.parent_id:
            self._open_outline(hit.parent_id, hit.entity_id)
        elif hit.entity_type == "mindmap":
            self._open_mindmap(hit.entity_id)
        elif hit.entity_type == "mindmap_node" and hit.parent_id:
            self._open_mindmap(hit.parent_id)
            self.mindmap_page.controller.reveal_node(hit.entity_id)
            self.mindmap_page.canvas.center_on_node(hit.entity_id)
        elif hit.entity_type == "document":
            self.switchTo(self.documents_page)
        elif hit.entity_type == "flashcard":
            self.switchTo(self.flashcards_page)

    # --- Window Geometry Persistence & Centering ---
    def moveEvent(self, event: QMoveEvent) -> None:
        super().moveEvent(event)
        if (
            not getattr(self, "_restoring_geometry", True)
            and self.isVisible()
            and not self.isMaximized()
            and not self.isMinimized()
        ):
            self._last_normal_geometry = QRect(self.pos(), self.size())

    def resizeEvent(self, event: QResizeEvent) -> None:
        super().resizeEvent(event)
        if (
            not getattr(self, "_restoring_geometry", True)
            and self.isVisible()
            and not self.isMaximized()
            and not self.isMinimized()
        ):
            self._last_normal_geometry = QRect(self.pos(), self.size())

    def center_on_screen(self, avail: QRect | None = None) -> None:
        screen = self.screen() or QGuiApplication.primaryScreen()
        if avail is not None:
            area = avail
        elif screen is not None:
            area = screen.availableGeometry()
        else:
            area = QRect(0, 0, 1440, 900)

        w = min(self.width(), max(self.minimumWidth(), area.width() - 24))
        h = min(self.height(), max(self.minimumHeight(), area.height() - 24))
        if w != self.width() or h != self.height():
            self.resize(w, h)
        actual_w, actual_h = self.width(), self.height()
        x = area.x() + max(0, (area.width() - actual_w) // 2)
        y = area.y() + max(0, (area.height() - actual_h) // 2)
        self.move(x, y)
        self._last_normal_geometry = QRect(x, y, actual_w, actual_h)

    def restore_window_geometry(self) -> None:
        self._restoring_geometry = True
        try:
            cfg = self._ctx.config
            saved_w = int(cfg.get("window_width", 1380) or 1380)
            saved_h = int(cfg.get("window_height", 860) or 860)
            saved_x = cfg.get("window_x", None)
            saved_y = cfg.get("window_y", None)
            self._start_maximized = bool(cfg.get("window_maximized", False))

            primary = QGuiApplication.primaryScreen()
            avail = primary.availableGeometry() if primary else QRect(0, 0, 1440, 900)
            clamped_w = min(max(self.minimumWidth(), saved_w), max(self.minimumWidth(), avail.width() - 24))
            clamped_h = min(max(self.minimumHeight(), saved_h), max(self.minimumHeight(), avail.height() - 24))
            self.resize(clamped_w, clamped_h)

            if saved_x is not None and saved_y is not None:
                cand_rect = QRect(int(saved_x), int(saved_y), clamped_w, clamped_h)
                matched_area: QRect | None = None
                for scr in QGuiApplication.screens():
                    s_avail = scr.availableGeometry()
                    inter = cand_rect.intersected(s_avail)
                    if (
                        inter.width() >= 160
                        and inter.height() >= 80
                        and cand_rect.top() >= s_avail.top() - 8
                    ):
                        matched_area = s_avail
                        break
                if matched_area is not None:
                    fit_w = min(clamped_w, max(self.minimumWidth(), matched_area.width() - 24))
                    fit_h = min(clamped_h, max(self.minimumHeight(), matched_area.height() - 24))
                    if fit_w != self.width() or fit_h != self.height():
                        self.resize(fit_w, fit_h)
                    x = max(
                        matched_area.x(),
                        min(int(saved_x), matched_area.right() - self.width() + 1),
                    )
                    y = max(
                        matched_area.y(),
                        min(int(saved_y), matched_area.bottom() - self.height() + 1),
                    )
                    self.move(x, y)
                    self._last_normal_geometry = QRect(x, y, self.width(), self.height())
                    return

            self.center_on_screen(avail)
        finally:
            self._restoring_geometry = False

    def save_window_geometry(self, *, persist: bool = True) -> None:
        is_max = self.isMaximized() or self._was_maximized_before_tray
        rect = self._last_normal_geometry
        if rect is None or (self.isVisible() and not self.isMaximized() and not self.isMinimized()):
            rect = QRect(self.pos(), self.size())
        self._ctx.config.update(
            {
                "window_x": int(rect.x()),
                "window_y": int(rect.y()),
                "window_width": int(rect.width()),
                "window_height": int(rect.height()),
                "window_maximized": bool(is_max),
            },
            persist=persist,
        )

    def show_on_startup(self) -> None:
        if self._start_maximized:
            self.showMaximized()
        else:
            target_pos = QPoint(self.pos())
            self.show()
            self.showNormal()
            if self.pos() != target_pos and self._last_normal_geometry is not None:
                self.move(self._last_normal_geometry.topLeft())
        self.raise_()
        self.activateWindow()

    # --- Tray, Close [X], 4-Option Exit Dialog & Restart ---
    def _on_tray_activated(self, reason: QSystemTrayIcon.ActivationReason) -> None:
        if reason in (
            QSystemTrayIcon.ActivationReason.Trigger,
            QSystemTrayIcon.ActivationReason.DoubleClick,
        ):
            self.restore_from_tray()

    def restore_from_tray(self) -> None:
        was_max = self._was_maximized_before_tray or self.isMaximized()
        self._was_maximized_before_tray = False
        if was_max:
            self.showMaximized()
        else:
            self.show()
            self.showNormal()
        self.raise_()
        self.activateWindow()

    def hide_to_tray(self) -> None:
        self._was_maximized_before_tray = self.isMaximized()
        self.save_window_geometry(persist=True)
        self.mindmap_page.flush_save()
        self.hide()
        if hasattr(self, "tray_icon") and QSystemTrayIcon.isSystemTrayAvailable():
            self.tray_icon.showMessage(
                f"{APP_NAME} đang chạy ngầm",
                "Cửa sổ đã ẩn xuống khay hệ thống. Nhấn biểu tượng để mở lại.",
                QSystemTrayIcon.MessageIcon.Information,
                2000,
            )

    def closeEvent(self, event: QCloseEvent) -> None:
        """[X] defaults to full quit unless user explicitly enabled minimize_to_tray_on_close."""
        if self._force_quit:
            self.save_window_geometry(persist=True)
            self.cleanup()
            event.accept()
            return

        if bool(self._ctx.config.get("minimize_to_tray_on_close", False)):
            event.ignore()
            self.hide_to_tray()
        else:
            self.save_window_geometry(persist=True)
            self.cleanup()
            self._force_quit = True
            if hasattr(self, "tray_icon"):
                self.tray_icon.hide()
            event.accept()
            QApplication.quit()
            if not os.environ.get("STUDYMAP_TESTING"):
                QTimer.singleShot(50, lambda: os._exit(0))

    def confirm_and_quit(self) -> None:
        """Mandatory 4-option exit dialog: Cancel, Quit Completely, Restart, Hide to Tray."""
        msg_box = QMessageBox(self)
        msg_box.setWindowTitle("Xác nhận thao tác ứng dụng")
        msg_box.setIcon(QMessageBox.Icon.Question)
        msg_box.setText(
            f"Bạn muốn thực hiện thao tác nào với {APP_NAME}?\n\n"
            "• Thoát hẳn: Lưu toàn bộ Mindmap và đóng hoàn toàn ứng dụng.\n"
            "• Khởi động lại: Làm mới hoàn toàn phiên làm việc.\n"
            "• Ẩn xuống Tray: Giữ ứng dụng chạy ngầm ở khay hệ thống.\n"
            "• Hủy thao tác: Tiếp tục làm việc bình thường."
        )

        btn_cancel = msg_box.addButton("Hủy thao tác", QMessageBox.ButtonRole.RejectRole)
        btn_quit = msg_box.addButton("🛑 Thoát hẳn", QMessageBox.ButtonRole.DestructiveRole)
        btn_restart = msg_box.addButton("🔄 Khởi động lại", QMessageBox.ButtonRole.ActionRole)
        btn_tray = msg_box.addButton("⤓ Ẩn xuống Tray", QMessageBox.ButtonRole.ActionRole)
        msg_box.setDefaultButton(btn_cancel)
        msg_box.exec()

        clicked = msg_box.clickedButton()
        if clicked == btn_quit:
            self.quit_application()
        elif clicked == btn_restart:
            self.restart_application()
        elif clicked == btn_tray:
            self.hide_to_tray()

    def cleanup(self) -> None:
        if self._cleaned_up:
            return
        self._cleaned_up = True
        try:
            self.mindmap_page.flush_save()
        except Exception:
            pass
        try:
            self.study_center_page.cleanup()
        except Exception:
            pass
        try:
            self._ctx.coordinator.cancel_all()
        except Exception:
            pass
        try:
            if self._single_instance is not None:
                self._single_instance.close()
        except Exception:
            pass
        try:
            self._ctx.config.save()
        except Exception:
            pass
        try:
            self._ctx.db.dispose()
        except Exception:
            pass

    def quit_application(self) -> None:
        self._force_quit = True
        self.save_window_geometry(persist=True)
        self.hide()
        if hasattr(self, "tray_icon"):
            self.tray_icon.hide()
        self.cleanup()
        self.close()
        QApplication.quit()
        if not os.environ.get("STUDYMAP_TESTING"):
            QTimer.singleShot(50, lambda: os._exit(0))

    def restart_application(self) -> None:
        self._force_quit = True
        self.save_window_geometry(persist=True)
        self.hide()
        if hasattr(self, "tray_icon"):
            self.tray_icon.hide()
        self.cleanup()

        python_exe = sys.executable
        if os.name == "nt":
            pw = os.path.join(os.path.dirname(python_exe), "pythonw.exe")
            if os.path.isfile(pw):
                python_exe = pw
        cmd = [python_exe, "-m", "study_map_studio.app"]
        popen_kwargs: dict = {
            "cwd": os.getcwd(),
            "env": os.environ.copy(),
            "close_fds": True,
        }
        if os.name == "nt":
            popen_kwargs["creationflags"] = (
                getattr(subprocess, "DETACHED_PROCESS", 0x00000008)
                | getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0x00000200)
            )
        try:
            subprocess.Popen(cmd, **popen_kwargs)
        except Exception:
            pass
        self.close()
        QApplication.quit()
        if not os.environ.get("STUDYMAP_TESTING"):
            QTimer.singleShot(50, lambda: os._exit(0))
