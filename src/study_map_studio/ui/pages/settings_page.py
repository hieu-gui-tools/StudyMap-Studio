"""Settings Page: Light/Dark Theme, Mindmap defaults, Window/Tray, Backup/Restore & DB Integrity."""

from __future__ import annotations

from datetime import datetime
from pathlib import Path

from PySide6.QtCore import Qt, QUrl, Signal
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (
    QButtonGroup,
    QCheckBox,
    QComboBox,
    QFileDialog,
    QFormLayout,
    QFrame,
    QGroupBox,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QRadioButton,
    QScrollArea,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from study_map_studio.export.professor_pdf_exporter import resolve_pdf_export_dir
from study_map_studio.mindmap.themes import MINDMAP_THEMES
from study_map_studio.ui.context import AppContext
from study_map_studio.ui.widgets.adaptive_button import AdaptivePushButton
from study_map_studio.ui.widgets.page_header import PageHeaderBar


class SettingsPage(QWidget):
    theme_changed_requested = Signal(str)  # "light" | "dark"
    open_search_requested = Signal()
    seed_demo_requested = Signal()
    database_restored = Signal()
    workspace_switched = Signal(str)  # workspace_id

    def __init__(self, ctx: AppContext, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._ctx = ctx
        self.setObjectName("settingsPage")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self._syncing = False

        outer = QVBoxLayout(self)
        outer.setContentsMargins(18, 14, 18, 14)
        outer.setSpacing(12)

        self.header = PageHeaderBar(
            title="Cài đặt Hệ thống & Dữ liệu",
            subtitle="Tùy chỉnh giao diện Sáng/Tối, hành vi cửa sổ, sao lưu và kiểm tra toàn vẹn CSDL.",
            breadcrumb="StudyMap Studio  ›  Cài đặt",
        )
        self.header.search_requested.connect(self.open_search_requested.emit)
        outer.addWidget(self.header)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        outer.addWidget(scroll, 1)

        body = QWidget()
        layout = QVBoxLayout(body)
        layout.setContentsMargins(0, 0, 6, 14)
        layout.setSpacing(14)
        scroll.setWidget(body)

        # Card 1: Theme & Mindmap Defaults
        appearance_card = QFrame()
        appearance_card.setObjectName("SectionCard")
        app_lay = QVBoxLayout(appearance_card)
        app_lay.setContentsMargins(18, 16, 18, 16)
        app_lay.setSpacing(12)

        app_title = QLabel("🎨 Giao diện & Mindmap mặc định")
        app_title.setObjectName("sectionTitle")
        app_lay.addWidget(app_title)

        theme_grp = QGroupBox("Chế độ hiển thị (Sáng && Tối)")
        tg_lay = QHBoxLayout(theme_grp)
        tg_lay.setSpacing(14)
        self.light_radio = QRadioButton("☀ Chế độ Sáng (Light Mode)")
        self.dark_radio = QRadioButton("🌙 Chế độ Tối (Dark Mode)")
        self.theme_btn_group = QButtonGroup(self)
        self.theme_btn_group.addButton(self.light_radio)
        self.theme_btn_group.addButton(self.dark_radio)

        self.theme_combo = QComboBox()
        self.theme_combo.addItem("Light Mode", "light")
        self.theme_combo.addItem("Dark Mode", "dark")

        self.light_radio.toggled.connect(
            lambda checked: checked and not self._syncing and self._emit_theme("light")
        )
        self.dark_radio.toggled.connect(
            lambda checked: checked and not self._syncing and self._emit_theme("dark")
        )
        self.theme_combo.currentIndexChanged.connect(self._on_theme_combo_changed)

        tg_lay.addWidget(self.light_radio)
        tg_lay.addWidget(self.dark_radio)
        tg_lay.addStretch(1)
        tg_lay.addWidget(self.theme_combo)
        app_lay.addWidget(theme_grp)

        mm_row = QHBoxLayout()
        mm_row.addWidget(QLabel("Theme Mindmap toàn cục:"))
        self.default_mm_theme_combo = QComboBox()
        for tid, th in MINDMAP_THEMES.items():
            self.default_mm_theme_combo.addItem(th.name, tid)
        self.default_mm_theme_combo.currentIndexChanged.connect(self._save_mindmap_defaults)
        mm_row.addWidget(self.default_mm_theme_combo)

        self.apply_all_mm_theme_btn = QPushButton("Áp dụng tất cả")
        self.apply_all_mm_theme_btn.setToolTip(
            "Áp dụng theme Mindmap đang chọn làm theme toàn cục cho mọi thẻ Mindmap"
        )
        self.apply_all_mm_theme_btn.clicked.connect(lambda: self._apply_global_mindmap_theme(notify=True))
        mm_row.addWidget(self.apply_all_mm_theme_btn)

        mm_row.addSpacing(16)
        mm_row.addWidget(QLabel("Chu kỳ tự động lưu (ms):"))
        self.autosave_spin = QSpinBox()
        self.autosave_spin.setRange(800, 30000)
        self.autosave_spin.setSingleStep(500)
        self.autosave_spin.valueChanged.connect(self._save_mindmap_defaults)
        mm_row.addWidget(self.autosave_spin)
        mm_row.addStretch(1)
        app_lay.addLayout(mm_row)
        layout.addWidget(appearance_card)

        # Card 2: Window & System Tray Behavior
        win_card = QFrame()
        win_card.setObjectName("SectionCard")
        win_lay = QVBoxLayout(win_card)
        win_lay.setContentsMargins(18, 16, 18, 16)
        win_lay.setSpacing(10)

        win_title = QLabel("🪟 Cửa sổ & Khay hệ thống (System Tray)")
        win_title.setObjectName("sectionTitle")
        win_lay.addWidget(win_title)

        self.tray_close_chk = QCheckBox(
            "Thu nhỏ xuống khay hệ thống khi bấm nút [X] (mặc định tắt — bấm [X] sẽ thoát hẳn)"
        )
        self.tray_close_chk.toggled.connect(self._save_tray_setting)
        win_lay.addWidget(self.tray_close_chk)
        layout.addWidget(win_card)

        # Card 3: Data Storage, Backup, Restore & Integrity
        data_card = QFrame()
        data_card.setObjectName("SectionCard")
        data_lay = QVBoxLayout(data_card)
        data_lay.setContentsMargins(18, 16, 18, 16)
        data_lay.setSpacing(10)

        data_title = QLabel("🗄 Dữ liệu Offline, Sao lưu & Toàn vẹn")
        data_title.setObjectName("sectionTitle")
        data_lay.addWidget(data_title)

        self.storage_lbl = QLabel(
            f"Thư mục dữ liệu: {self._ctx.paths.root}\n"
            f"Tệp CSDL SQLite: {self._ctx.paths.db_path}"
        )
        self.storage_lbl.setObjectName("mutedLabel")
        self.storage_lbl.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        data_lay.addWidget(self.storage_lbl)

        btn_row = QHBoxLayout()
        btn_row.setSpacing(10)
        check_btn = AdaptivePushButton("🛡 Kiểm tra toàn vẹn\nCơ sở dữ liệu")
        check_btn.clicked.connect(self._check_db_integrity)

        backup_btn = AdaptivePushButton("💾 Sao lưu ngay\n(.db Backup)")
        backup_btn.setObjectName("primaryBtn")
        backup_btn.clicked.connect(self._backup_database)

        restore_btn = AdaptivePushButton("♻ Khôi phục dữ liệu\ntừ bản sao lưu")
        restore_btn.setObjectName("warningBtn")
        restore_btn.clicked.connect(self._restore_database)

        seed_btn = AdaptivePushButton("🫁 Nạp dữ liệu mẫu\n(Sinh lý học — 20 câu)")
        seed_btn.clicked.connect(self.seed_demo_requested.emit)

        for b in (check_btn, backup_btn, restore_btn, seed_btn):
            btn_row.addWidget(b, 1)
        data_lay.addLayout(btn_row)

        pdf_dir_lbl = QLabel("📄 Thư mục xuất PDF mặc định (tự tạo thư mục con theo tên Môn học):")
        pdf_dir_lbl.setObjectName("mutedLabel")
        data_lay.addWidget(pdf_dir_lbl)

        pdf_dir_row = QHBoxLayout()
        pdf_dir_row.setSpacing(8)
        self.pdf_export_dir_edit = QLineEdit()
        self.pdf_export_dir_edit.setPlaceholderText(
            f"Mặc định: {self._ctx.paths.exports_dir} (hỏi nơi lưu khi xuất)"
        )
        self.pdf_export_dir_edit.editingFinished.connect(self._save_pdf_export_dir)

        self.browse_pdf_dir_btn = QPushButton("📂 Chọn thư mục...")
        self.browse_pdf_dir_btn.setToolTip(
            "Khi đặt thư mục tại đây, xuất PDF sẽ tự động lưu thẳng vào <Thư mục>/<Tên môn học>/<file>.pdf"
        )
        self.browse_pdf_dir_btn.clicked.connect(self._browse_pdf_export_dir)

        self.reset_pdf_dir_btn = QPushButton("↺ Mặc định")
        self.reset_pdf_dir_btn.setToolTip("Xóa thư mục tùy chọn để dùng thư mục mặc định và hỏi nơi lưu")
        self.reset_pdf_dir_btn.clicked.connect(lambda: self.set_pdf_export_dir(""))

        self.open_pdf_dir_btn = QPushButton("📁 Mở")
        self.open_pdf_dir_btn.setToolTip("Mở thư mục xuất PDF hiện tại trong File Explorer")
        self.open_pdf_dir_btn.clicked.connect(self._open_pdf_export_dir)

        pdf_dir_row.addWidget(self.pdf_export_dir_edit, 1)
        pdf_dir_row.addWidget(self.browse_pdf_dir_btn)
        pdf_dir_row.addWidget(self.reset_pdf_dir_btn)
        pdf_dir_row.addWidget(self.open_pdf_dir_btn)
        data_lay.addLayout(pdf_dir_row)

        layout.addWidget(data_card)

        # Card 4: Multi-Workspace Management & Package Export/Import
        ws_card = QFrame()
        ws_card.setObjectName("SectionCard")
        ws_lay = QVBoxLayout(ws_card)
        ws_lay.setContentsMargins(18, 16, 18, 16)
        ws_lay.setSpacing(10)

        ws_title = QLabel("🗂 Không gian Học tập (Multi-Workspace)")
        ws_title.setObjectName("sectionTitle")
        ws_lay.addWidget(ws_title)

        ws_row = QHBoxLayout()
        ws_row.addWidget(QLabel("Workspace đang chọn:"))
        self.ws_combo = QComboBox()
        ws_row.addWidget(self.ws_combo, 1)
        switch_ws_btn = QPushButton("Chuyển Workspace")
        switch_ws_btn.setObjectName("primaryBtn")
        switch_ws_btn.clicked.connect(self._switch_workspace)
        ws_row.addWidget(switch_ws_btn)
        ws_lay.addLayout(ws_row)

        ws_btns = QHBoxLayout()
        new_ws_btn = QPushButton("+ Tạo mới")
        new_ws_btn.clicked.connect(self._create_workspace)
        ren_ws_btn = QPushButton("✏ Đổi tên")
        ren_ws_btn.clicked.connect(self._rename_workspace)
        del_ws_btn = QPushButton("🗑 Xóa")
        del_ws_btn.setObjectName("dangerBtn")
        del_ws_btn.clicked.connect(self._delete_workspace)
        exp_ws_btn = QPushButton("📦 Xuất gói (.zip)")
        exp_ws_btn.clicked.connect(self._export_workspace_zip)
        imp_ws_btn = QPushButton("📥 Nhập gói (.zip)")
        imp_ws_btn.clicked.connect(self._import_workspace_zip)
        for b in (new_ws_btn, ren_ws_btn, del_ws_btn, exp_ws_btn, imp_ws_btn):
            ws_btns.addWidget(b)
        ws_lay.addLayout(ws_btns)
        layout.addWidget(ws_card)

        # Card 5: Optional AI API Configuration
        ai_card = QFrame()
        ai_card.setObjectName("SectionCard")
        ai_lay = QVBoxLayout(ai_card)
        ai_lay.setContentsMargins(18, 16, 18, 16)
        ai_lay.setSpacing(10)

        ai_title = QLabel("🤖 Kết nối AI API (Tùy chọn — Ứng dụng vẫn chạy Offline không cần API)")
        ai_title.setObjectName("sectionTitle")
        ai_lay.addWidget(ai_title)

        ai_form = QFormLayout()
        ai_form.setSpacing(8)
        self.ai_provider_combo = QComboBox()
        for k, lbl in (
            ("none", "Tắt — Chỉ dùng Prompt Generator Offline"),
            ("openai", "OpenAI / OpenAI-Compatible API"),
            ("gemini", "Google Gemini API"),
            ("claude", "Anthropic Claude API"),
            ("ollama", "Ollama (Local LLM)"),
        ):
            self.ai_provider_combo.addItem(lbl, k)
        ai_form.addRow("Nhà cung cấp:", self.ai_provider_combo)

        self.ai_url_edit = QLineEdit()
        self.ai_url_edit.setPlaceholderText("Để trống dùng URL mặc định (ví dụ Ollama: http://localhost:11434)")
        ai_form.addRow("Endpoint URL:", self.ai_url_edit)

        self.ai_model_edit = QLineEdit()
        self.ai_model_edit.setPlaceholderText("Ví dụ: gpt-4o-mini, gemini-2.5-flash, llama3.1")
        ai_form.addRow("Model:", self.ai_model_edit)

        self.ai_key_edit = QLineEdit()
        self.ai_key_edit.setEchoMode(QLineEdit.EchoMode.Password)
        self.ai_key_edit.setPlaceholderText("API Key (không bắt buộc nếu dùng Ollama hoặc Offline)")
        ai_form.addRow("API Key:", self.ai_key_edit)
        ai_lay.addLayout(ai_form)

        save_ai_btn = QPushButton("💾 Lưu cấu hình AI")
        save_ai_btn.setObjectName("primaryBtn")
        save_ai_btn.clicked.connect(self._save_ai_config)
        ai_lay.addWidget(save_ai_btn, alignment=Qt.AlignmentFlag.AlignRight)
        layout.addWidget(ai_card)

        layout.addStretch(1)

        self.sync_from_config()

    def sync_from_config(self) -> None:
        self._syncing = True
        try:
            theme = self._ctx.config.get("theme", "light")
            is_dark = theme == "dark"
            self.light_radio.setChecked(not is_dark)
            self.dark_radio.setChecked(is_dark)

            self.theme_combo.blockSignals(True)
            idx = self.theme_combo.findData("dark" if is_dark else "light")
            if idx >= 0:
                self.theme_combo.setCurrentIndex(idx)
            self.theme_combo.blockSignals(False)

            mm_theme = self._ctx.config.get("default_mindmap_theme", "ocean_blue")
            m_idx = self.default_mm_theme_combo.findData(mm_theme)
            if m_idx >= 0:
                self.default_mm_theme_combo.setCurrentIndex(m_idx)

            self.autosave_spin.setValue(int(self._ctx.config.get("autosave_interval_ms", 2500)))
            self.tray_close_chk.setChecked(
                bool(self._ctx.config.get("minimize_to_tray_on_close", False))
            )
            self.pdf_export_dir_edit.setText(
                str(self._ctx.config.get("default_pdf_export_dir", "") or "")
            )

            # Workspaces
            self.ws_combo.blockSignals(True)
            self.ws_combo.clear()
            for ws in self._ctx.workspace_service.list_workspaces():
                tag = " (Mặc định)" if ws.is_default else ""
                self.ws_combo.addItem(f"{ws.name}{tag}", ws.id)
            ws_idx = self.ws_combo.findData(self._ctx.workspace_id)
            if ws_idx >= 0:
                self.ws_combo.setCurrentIndex(ws_idx)
            self.ws_combo.blockSignals(False)

            # Optional AI API
            ai_idx = self.ai_provider_combo.findData(self._ctx.config.get("ai_provider", "none"))
            self.ai_provider_combo.setCurrentIndex(ai_idx if ai_idx >= 0 else 0)
            self.ai_url_edit.setText(str(self._ctx.config.get("ai_base_url", "")))
            self.ai_model_edit.setText(str(self._ctx.config.get("ai_model", "")))
            self.ai_key_edit.setText(str(self._ctx.config.get("ai_api_key", "")))
        finally:
            self._syncing = False

    def _emit_theme(self, theme_name: str) -> None:
        self.theme_changed_requested.emit(theme_name)

    def _on_theme_combo_changed(self, idx: int) -> None:
        if self._syncing or idx < 0:
            return
        theme_name = str(self.theme_combo.itemData(idx))
        self._emit_theme(theme_name)

    def _save_mindmap_defaults(self) -> None:
        if self._syncing:
            return
        theme_id = str(self.default_mm_theme_combo.currentData() or "ocean_blue")
        self._ctx.config.update(
            {
                "default_mindmap_theme": theme_id,
                "autosave_interval_ms": int(self.autosave_spin.value()),
            },
            persist=True,
        )
        self._apply_global_mindmap_theme(notify=False)

    def _apply_global_mindmap_theme(self, *, notify: bool = False) -> None:
        theme_id = str(self.default_mm_theme_combo.currentData() or "ocean_blue")
        self._ctx.config.set("default_mindmap_theme", theme_id, persist=True)
        count = self._ctx.mindmap_service.apply_theme_to_all(self._ctx.workspace_id, theme_id)
        self._ctx.event_bus.mindmap_changed.emit("")
        if notify:
            QMessageBox.information(
                self,
                "Đã áp dụng theme toàn cục",
                f"Đã cập nhật theme cho {count} Mindmap và làm mặc định toàn ứng dụng.",
            )

    def _save_tray_setting(self, checked: bool) -> None:
        if self._syncing:
            return
        self._ctx.config.set("minimize_to_tray_on_close", bool(checked), persist=True)

    def set_pdf_export_dir(self, path_str: str) -> None:
        cleaned = str(path_str or "").strip()
        self.pdf_export_dir_edit.blockSignals(True)
        self.pdf_export_dir_edit.setText(cleaned)
        self.pdf_export_dir_edit.blockSignals(False)
        self._ctx.config.set("default_pdf_export_dir", cleaned, persist=True)

    def _save_pdf_export_dir(self) -> None:
        if self._syncing:
            return
        self.set_pdf_export_dir(self.pdf_export_dir_edit.text())

    def _browse_pdf_export_dir(self) -> None:
        start_dir = str(
            self.pdf_export_dir_edit.text().strip() or self._ctx.paths.exports_dir
        )
        chosen = QFileDialog.getExistingDirectory(
            self,
            "Chọn thư mục xuất PDF mặc định",
            start_dir,
        )
        if chosen:
            self.set_pdf_export_dir(chosen)

    def _open_pdf_export_dir(self) -> None:
        folder = resolve_pdf_export_dir(
            self.pdf_export_dir_edit.text(),
            self._ctx.paths.exports_dir,
            create=True,
        )
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(folder)))

    def _check_db_integrity(self) -> None:
        ok, detail = self._ctx.db.check_integrity()
        if ok:
            QMessageBox.information(
                self, "Kiểm tra toàn vẹn", "Cơ sở dữ liệu SQLite hoàn toàn khỏe mạnh (OK)."
            )
        else:
            QMessageBox.warning(self, "Phát hiện vấn đề", f"Chi tiết: {detail}")

    def _backup_database(self) -> None:
        default_name = f"studymap_backup_{datetime.now().strftime('%Y%m%d_%H%M%S')}.db"
        dest_default = self._ctx.paths.backups_dir / default_name
        path_str, _ = QFileDialog.getSaveFileName(
            self,
            "Chọn nơi lưu bản sao lưu CSDL",
            str(dest_default),
            "SQLite Backup (*.db)",
        )
        if not path_str:
            return
        saved = self._ctx.db.backup_to(Path(path_str))
        QMessageBox.information(self, "Sao lưu thành công", f"Đã lưu bản sao lưu tại:\n{saved}")

    def _restore_database(self) -> None:
        path_str, _ = QFileDialog.getOpenFileName(
            self,
            "Chọn tệp sao lưu để khôi phục",
            str(self._ctx.paths.backups_dir),
            "SQLite Backup (*.db)",
        )
        if not path_str:
            return
        ans = QMessageBox.question(
            self,
            "Xác nhận khôi phục",
            "Khôi phục sẽ thay thế cơ sở dữ liệu hiện tại bằng tệp sao lưu đã chọn.\nBạn chắc chắn muốn tiếp tục?",
        )
        if ans != QMessageBox.StandardButton.Yes:
            return
        try:
            self._ctx.db.restore_from(Path(path_str))
        except Exception as exc:
            QMessageBox.critical(self, "Lỗi khôi phục", str(exc))
            return
        self.database_restored.emit()
        QMessageBox.information(self, "Khôi phục thành công", "Dữ liệu đã được khôi phục an toàn.")

    def _switch_workspace(self) -> None:
        ws_id = self.ws_combo.currentData()
        if ws_id and str(ws_id) != self._ctx.workspace_id:
            self.workspace_switched.emit(str(ws_id))

    def _create_workspace(self) -> None:
        name, ok = QInputDialog.getText(self, "Workspace mới", "Tên không gian học tập:")
        if ok and name.strip():
            ws = self._ctx.workspace_service.create_workspace(name.strip())
            self.workspace_switched.emit(ws.id)

    def _rename_workspace(self) -> None:
        ws_id = self.ws_combo.currentData()
        if not ws_id:
            return
        name, ok = QInputDialog.getText(self, "Đổi tên Workspace", "Tên mới:")
        if ok and name.strip():
            self._ctx.workspace_service.rename_workspace(str(ws_id), name.strip())
            self.sync_from_config()

    def _delete_workspace(self) -> None:
        ws_id = self.ws_combo.currentData()
        if not ws_id:
            return
        try:
            self._ctx.workspace_service.delete_workspace(str(ws_id))
        except Exception as exc:
            QMessageBox.warning(self, "Không thể xóa", str(exc))
            return
        ws = self._ctx.workspace_service.ensure_default_workspace()
        self.workspace_switched.emit(ws.id)

    def _export_workspace_zip(self) -> None:
        dest, _ = QFileDialog.getSaveFileName(
            self,
            "Xuất gói Workspace (.zip)",
            str(self._ctx.paths.exports_dir / "workspace_package.zip"),
            "Zip Archive (*.zip)",
        )
        if dest:
            saved = self._ctx.workspace_service.export_workspace_package(
                self._ctx.workspace_id, Path(dest)
            )
            QMessageBox.information(self, "Xuất thành công", f"Đã lưu gói Workspace tại:\n{saved}")

    def _import_workspace_zip(self) -> None:
        src, _ = QFileDialog.getOpenFileName(
            self, "Nhập gói Workspace (.zip)", str(self._ctx.paths.exports_dir), "Zip Archive (*.zip)"
        )
        if not src:
            return
        try:
            ws = self._ctx.workspace_service.import_workspace_package(Path(src))
        except Exception as exc:
            QMessageBox.critical(self, "Lỗi nhập Workspace", str(exc))
            return
        self.workspace_switched.emit(ws.id)
        QMessageBox.information(self, "Nhập thành công", f"Đã nhập và chuyển sang Workspace '{ws.name}'.")

    def _save_ai_config(self) -> None:
        self._ctx.config.update(
            {
                "ai_provider": str(self.ai_provider_combo.currentData() or "none"),
                "ai_base_url": self.ai_url_edit.text().strip(),
                "ai_model": self.ai_model_edit.text().strip(),
                "ai_api_key": self.ai_key_edit.text().strip(),
            },
            persist=True,
        )
        QMessageBox.information(self, "Đã lưu", "Đã lưu cấu hình AI API.")
