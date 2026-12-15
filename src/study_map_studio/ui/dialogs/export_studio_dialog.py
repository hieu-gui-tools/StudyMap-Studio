"""Export Studio Dialog: PNG, SVG, PDF (multi-page/split), Word DOCX + Live Preview."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QDoubleSpinBox,
    QFileDialog,
    QFormLayout,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QMessageBox,
    QScrollArea,
    QSpinBox,
    QSplitter,
    QTableWidget,
    QTableWidgetItem,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from study_map_studio.export.models import ExportOptions
from study_map_studio.export.professor_pdf_exporter import (
    resolve_pdf_export_dir,
    sanitize_pdf_filename,
)
from study_map_studio.export.scene_renderer import render_preview_pixmap
from study_map_studio.mindmap.models import MindmapVisualOptions
from study_map_studio.mindmap.themes import MINDMAP_THEMES
from study_map_studio.services.mindmap_service import MindmapAggregate
from study_map_studio.ui.context import AppContext
from study_map_studio.ui.widgets.adaptive_button import AdaptivePushButton


class ExportStudioDialog(QDialog):
    """Export configuration + Live Preview + Export History."""

    def __init__(
        self,
        ctx: AppContext,
        mindmap_id: str,
        *,
        selected_node_id: str | None = None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle("Export Studio — Xuất Word, PDF, PNG, SVG")
        self.resize(1020, 680)
        self._ctx = ctx
        self._mindmap_id = mindmap_id
        self._selected_node_id = selected_node_id
        self._agg: MindmapAggregate = ctx.mindmap_service.load_mindmap(mindmap_id)

        outer = QVBoxLayout(self)
        outer.setContentsMargins(16, 14, 16, 14)
        outer.setSpacing(10)

        self.tabs = QTabWidget()
        outer.addWidget(self.tabs, 1)

        # --- Tab 1: Export & Preview ---
        tab1 = QWidget()
        t1_lay = QVBoxLayout(tab1)
        t1_lay.setContentsMargins(10, 10, 10, 10)
        t1_lay.setSpacing(10)

        splitter = QSplitter(Qt.Orientation.Horizontal)
        t1_lay.addWidget(splitter, 1)

        # Left Config Panel
        cfg_scroll = QScrollArea()
        cfg_scroll.setWidgetResizable(True)
        cfg_widget = QWidget()
        form = QFormLayout(cfg_widget)
        form.setSpacing(8)

        self.fmt_combo = QComboBox()
        self.fmt_combo.addItem("PNG (Ảnh chất lượng cao)", "png")
        self.fmt_combo.addItem("SVG (Vector sắc nét)", "svg")
        self.fmt_combo.addItem("PDF (Tài liệu nhiều trang)", "pdf")
        self.fmt_combo.addItem("Word (.docx — Ảnh + Dàn ý)", "docx")
        self.fmt_combo.addItem("JSON (.json — Import vào StudyMap Android)", "json")
        form.addRow("Định dạng xuất:", self.fmt_combo)

        self.scope_combo = QComboBox()
        for k, lbl in (
            ("all", "Toàn bộ Mindmap (Mở rộng tất cả)"),
            ("current_view", "Đúng các tầng đang mở (Current View)"),
            ("selected_branch", "Nhánh đang chọn"),
            ("selected_node", "Chỉ Node đang chọn"),
            ("level_1", "Root + Cấp 1"),
            ("level_2", "Root + Cấp 1–2"),
            ("level_3", "Root + Cấp 1–3"),
        ):
            self.scope_combo.addItem(lbl, k)
        self.scope_combo.currentIndexChanged.connect(self._refresh_preview)
        form.addRow("Phạm vi xuất:", self.scope_combo)

        self.theme_combo = QComboBox()
        for tid, th in MINDMAP_THEMES.items():
            self.theme_combo.addItem(th.name, tid)
        t_idx = self.theme_combo.findData(self._agg.view_state.theme_id)
        if t_idx >= 0:
            self.theme_combo.setCurrentIndex(t_idx)
        self.theme_combo.currentIndexChanged.connect(self._refresh_preview)
        form.addRow("Theme Mindmap:", self.theme_combo)

        self.font_combo = QComboBox()
        for fam in ("Segoe UI", "Aptos", "Arial", "Noto Sans"):
            self.font_combo.addItem(fam, fam)
        self.font_combo.currentIndexChanged.connect(self._refresh_preview)
        form.addRow("Font chữ:", self.font_combo)

        self.transparent_chk = QCheckBox("Nền trong suốt (PNG / SVG)")
        self.transparent_chk.toggled.connect(self._refresh_preview)
        form.addRow("", self.transparent_chk)

        self.dpi_spin = QSpinBox()
        self.dpi_spin.setRange(96, 400)
        self.dpi_spin.setSingleStep(50)
        self.dpi_spin.setValue(220)
        form.addRow("Độ phân giải (DPI):", self.dpi_spin)

        self.scale_spin = QDoubleSpinBox()
        self.scale_spin.setRange(0.5, 2.5)
        self.scale_spin.setSingleStep(0.1)
        self.scale_spin.setValue(1.0)
        self.scale_spin.valueChanged.connect(self._refresh_preview)
        form.addRow("Tỷ lệ (Scale):", self.scale_spin)

        self.margin_spin = QSpinBox()
        self.margin_spin.setRange(10, 120)
        self.margin_spin.setValue(36)
        self.margin_spin.valueChanged.connect(self._refresh_preview)
        form.addRow("Lề (px):", self.margin_spin)

        self.page_size_combo = QComboBox()
        for k, lbl in (
            ("A4_LANDSCAPE", "A4 Ngang (Landscape)"),
            ("A4_PORTRAIT", "A4 Dọc (Portrait)"),
            ("A3_LANDSCAPE", "A3 Ngang (In sơ đồ lớn)"),
            ("POSTER", "Poster A2 Ngang"),
        ):
            self.page_size_combo.addItem(lbl, k)
        form.addRow("Khổ trang PDF:", self.page_size_combo)

        self.split_branch_chk = QCheckBox("Tự chia trang theo từng nhánh chính (PDF)")
        self.split_branch_chk.setChecked(True)
        form.addRow("", self.split_branch_chk)

        self.inc_title_chk = QCheckBox("Bao gồm tiêu đề & thông tin môn học")
        self.inc_title_chk.setChecked(True)
        form.addRow("", self.inc_title_chk)

        self.inc_page_num_chk = QCheckBox("Đánh số trang (PDF / Word)")
        self.inc_page_num_chk.setChecked(True)
        form.addRow("", self.inc_page_num_chk)

        self.inc_sources_chk = QCheckBox("Kèm tài liệu tham khảo")
        self.inc_sources_chk.setChecked(True)
        form.addRow("", self.inc_sources_chk)

        cfg_scroll.setWidget(cfg_widget)
        splitter.addWidget(cfg_scroll)

        # Right Preview Panel
        prev_widget = QWidget()
        pv_lay = QVBoxLayout(prev_widget)
        pv_lay.setContentsMargins(10, 0, 0, 0)
        pv_lay.setSpacing(8)
        pv_lay.addWidget(QLabel("👁 Xem trước bản xuất (Export Preview):"))

        self.preview_scroll = QScrollArea()
        self.preview_scroll.setWidgetResizable(True)
        self.preview_lbl = QLabel()
        self.preview_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.preview_scroll.setWidget(self.preview_lbl)
        pv_lay.addWidget(self.preview_scroll, 1)

        btn_row = QHBoxLayout()
        refresh_btn = AdaptivePushButton("🔄 Cập nhật\nXem trước")
        refresh_btn.clicked.connect(self._refresh_preview)
        export_btn = AdaptivePushButton("📤 Xuất File Ngay")
        export_btn.setObjectName("primaryBtn")
        export_btn.clicked.connect(self._do_export)
        close_btn = AdaptivePushButton("Đóng")
        close_btn.clicked.connect(self.accept)
        btn_row.addWidget(refresh_btn)
        btn_row.addStretch(1)
        btn_row.addWidget(close_btn)
        btn_row.addWidget(export_btn)
        pv_lay.addLayout(btn_row)

        splitter.addWidget(prev_widget)
        splitter.setSizes([380, 600])
        self.tabs.addTab(tab1, "Xuất && Xem trước")

        # --- Tab 2: Export History ---
        tab2 = QWidget()
        t2_lay = QVBoxLayout(tab2)
        t2_lay.setContentsMargins(10, 10, 10, 10)
        self.history_table = QTableWidget(0, 5)
        self.history_table.setHorizontalHeaderLabels(
            ["Định dạng", "Phạm vi", "Kích thước", "Thời gian", "Đường dẫn"]
        )
        self.history_table.horizontalHeader().setSectionResizeMode(4, QHeaderView.ResizeMode.Stretch)
        self.history_table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        t2_lay.addWidget(self.history_table)
        self.tabs.addTab(tab2, "Lịch sử xuất file")

        self._refresh_preview()
        self._reload_history()

    def build_options(self) -> ExportOptions:
        vis = MindmapVisualOptions(
            node_style=self._agg.view_state.visual.node_style,
            bg_style="transparent" if self.transparent_chk.isChecked() else self._agg.view_state.visual.bg_style,
            font_family=str(self.font_combo.currentData()),
            title_size=self._agg.view_state.visual.title_size,
            body_size=self._agg.view_state.visual.body_size,
            border_radius=self._agg.view_state.visual.border_radius,
            connector_width=self._agg.view_state.visual.connector_width,
        )
        return ExportOptions(
            export_format=str(self.fmt_combo.currentData()),
            scope=str(self.scope_combo.currentData()),
            selected_node_id=self._selected_node_id or self._agg.view_state.selected_node_id,
            theme_id=str(self.theme_combo.currentData()),
            transparent_background=self.transparent_chk.isChecked(),
            dpi=int(self.dpi_spin.value()),
            scale=float(self.scale_spin.value()),
            margin_px=int(self.margin_spin.value()),
            page_size=str(self.page_size_combo.currentData()),
            split_by_main_branch=self.split_branch_chk.isChecked(),
            include_title=self.inc_title_chk.isChecked(),
            include_subject_info=self.inc_title_chk.isChecked(),
            include_page_numbers=self.inc_page_num_chk.isChecked(),
            include_sources=self.inc_sources_chk.isChecked(),
            visual=vis,
        )

    def _refresh_preview(self) -> None:
        opts = self.build_options()
        pm = render_preview_pixmap(self._agg, opts)
        if not pm.isNull():
            self.preview_lbl.setPixmap(
                pm.scaled(
                    560,
                    480,
                    Qt.AspectRatioMode.KeepAspectRatio,
                    Qt.TransformationMode.SmoothTransformation,
                )
            )

    def _reload_history(self) -> None:
        rows = self._ctx.export_service.list_history()
        self.history_table.setUpdatesEnabled(False)
        try:
            self.history_table.setRowCount(len(rows))
            for idx, item in enumerate(rows):
                self.history_table.setItem(idx, 0, QTableWidgetItem(item.export_format))
                self.history_table.setItem(idx, 1, QTableWidgetItem(item.scope))
                self.history_table.setItem(idx, 2, QTableWidgetItem(f"{max(1, item.file_size // 1024)} KB"))
                self.history_table.setItem(idx, 3, QTableWidgetItem(item.created_at_text))
                self.history_table.setItem(idx, 4, QTableWidgetItem(item.file_path))
        finally:
            self.history_table.setUpdatesEnabled(True)

    def default_export_path(self, ext: str) -> Path:
        safe_title = sanitize_pdf_filename(self._agg.title, default="mindmap", max_len=64)
        if ext.lower() == "pdf":
            pdf_dir = resolve_pdf_export_dir(
                self._ctx.config.get("default_pdf_export_dir", ""),
                self._ctx.paths.exports_dir,
                self._agg.subject_name,
                create=True,
            )
            return pdf_dir / f"{safe_title}.pdf"
        return self._ctx.paths.exports_dir / f"{safe_title}.{ext}"

    def _do_export(self) -> None:
        opts = self.build_options()
        ext = opts.export_format
        default_path = self.default_export_path(ext)
        configured_pdf_dir = str(self._ctx.config.get("default_pdf_export_dir", "") or "").strip()
        if ext.lower() == "pdf" and configured_pdf_dir:
            dest_path = default_path
        else:
            filters = {
                "png": "PNG Image (*.png)",
                "svg": "SVG Vector (*.svg)",
                "pdf": "PDF Document (*.pdf)",
                "docx": "Word Document (*.docx)",
                "json": "JSON Mindmap (*.json)",
            }
            dest_str, _ = QFileDialog.getSaveFileName(
                self,
                "Chọn nơi lưu file xuất",
                str(default_path),
                filters.get(ext, "All Files (*.*)"),
            )
            if not dest_str:
                return
            dest_path = Path(dest_str)
        try:
            saved = self._ctx.export_service.export_mindmap(
                self._mindmap_id, dest_path, opts
            )
        except Exception as exc:
            QMessageBox.critical(self, "Lỗi xuất file", str(exc))
            return
        self._reload_history()
        QMessageBox.information(self, "Xuất thành công", f"Đã xuất file thành công tại:\n{saved}")
