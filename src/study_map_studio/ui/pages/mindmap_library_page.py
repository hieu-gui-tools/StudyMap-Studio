"""Mindmap Library Page: search, filter, create, duplicate, view history, and open Mindmaps."""

from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QComboBox,
    QFrame,
    QHBoxLayout,
    QHeaderView,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from study_map_studio.mindmap.themes import get_mindmap_theme
from study_map_studio.services.mindmap_service import MindmapSummaryItem
from study_map_studio.ui.context import AppContext
from study_map_studio.ui.dialogs.ai_studio_dialog import AIStudioDialog
from study_map_studio.ui.dialogs.compare_mindmaps_dialog import CompareMindmapsDialog
from study_map_studio.ui.dialogs.export_studio_dialog import ExportStudioDialog
from study_map_studio.ui.dialogs.mindmap_dialogs import CreateMindmapDialog, VersionHistoryDialog
from study_map_studio.ui.dialogs.template_gallery_dialog import TemplateGalleryDialog
from study_map_studio.ui.widgets.page_header import PageHeaderBar
from study_map_studio.utils.text import normalize_vi_search


class MindmapLibraryPage(QWidget):
    open_search_requested = Signal()

    def __init__(self, ctx: AppContext, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._ctx = ctx
        self.setObjectName("libraryPage")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self._items: list[MindmapSummaryItem] = []

        outer = QVBoxLayout(self)
        outer.setContentsMargins(18, 14, 18, 14)
        outer.setSpacing(12)

        self.header = PageHeaderBar(
            title="Thư viện Sơ đồ Tư duy",
            subtitle="Quản lý toàn bộ Mindmap theo câu hỏi đề cương và chủ đề độc lập.",
            breadcrumb="StudyMap Studio  ›  Thư viện Mindmap",
        )
        self.header.search_requested.connect(self.open_search_requested.emit)
        self.header.quick_create_mindmap.connect(self.create_mindmap_dialog)
        outer.addWidget(self.header)

        card = QFrame()
        card.setObjectName("SectionCard")
        c_lay = QVBoxLayout(card)
        c_lay.setContentsMargins(14, 12, 14, 12)
        c_lay.setSpacing(10)

        top = QHBoxLayout()
        self.search_edit = QLineEdit()
        self.search_edit.setPlaceholderText("Tìm nhanh Mindmap (hỗ trợ tiếng Việt không dấu)...")
        self.search_edit.textChanged.connect(lambda _t: self._populate_table())
        top.addWidget(self.search_edit, 2)

        self.subj_combo = QComboBox()
        self.subj_combo.currentIndexChanged.connect(lambda _i: self.refresh_data())
        top.addWidget(self.subj_combo, 1)

        new_btn = QPushButton("➕ Mindmap mới")
        new_btn.setObjectName("primaryBtn")
        new_btn.clicked.connect(self.create_mindmap_dialog)
        tpl_btn = QPushButton("🧩 Từ Mẫu")
        tpl_btn.clicked.connect(self._create_from_template)
        ai_btn = QPushButton("🤖 AI Prompt / JSON")
        ai_btn.clicked.connect(self._open_ai_import)
        cmp_btn = QPushButton("⚖ So sánh")
        cmp_btn.clicked.connect(self._open_compare)
        top.addWidget(new_btn)
        top.addWidget(tpl_btn)
        top.addWidget(ai_btn)
        top.addWidget(cmp_btn)
        c_lay.addLayout(top)

        self.table = QTableWidget(0, 5)
        self.table.setHorizontalHeaderLabels(
            ["Tên Mindmap", "Môn học", "Số Node", "Giao diện", "Cập nhật"]
        )
        self.table.setAlternatingRowColors(True)
        self.table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QTableWidget.SelectionMode.SingleSelection)
        self.table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        for col in (1, 2, 3, 4):
            self.table.horizontalHeader().setSectionResizeMode(
                col, QHeaderView.ResizeMode.ResizeToContents
            )
        self.table.itemDoubleClicked.connect(lambda _i: self._open_selected())
        c_lay.addWidget(self.table, 1)

        acts = QHBoxLayout()
        open_btn = QPushButton("🚀 Mở Mindmap")
        open_btn.setObjectName("primaryBtn")
        open_btn.clicked.connect(self._open_selected)
        dup_btn = QPushButton("📑 Nhân bản")
        dup_btn.clicked.connect(self._duplicate_selected)
        hist_btn = QPushButton("🕒 Lịch sử phiên bản")
        hist_btn.clicked.connect(self._history_selected)
        exp_btn = QPushButton("📤 Xuất file")
        exp_btn.setObjectName("successBtn")
        exp_btn.clicked.connect(self._export_selected)
        del_btn = QPushButton("🗑 Xóa")
        del_btn.setObjectName("dangerBtn")
        del_btn.clicked.connect(self._delete_selected)
        acts.addWidget(open_btn)
        acts.addWidget(dup_btn)
        acts.addWidget(hist_btn)
        acts.addWidget(exp_btn)
        acts.addStretch(1)
        acts.addWidget(del_btn)
        c_lay.addLayout(acts)

        outer.addWidget(card, 1)

    def refresh_data(self) -> None:
        subjects = self._ctx.subject_service.list_subject_overviews(self._ctx.workspace_id)
        cur = self.subj_combo.currentData()
        self.subj_combo.blockSignals(True)
        try:
            self.subj_combo.clear()
            self.subj_combo.addItem("Tất cả môn học", None)
            for s in subjects:
                self.subj_combo.addItem(f"{s.icon} {s.name}", s.id)
            if cur:
                idx = self.subj_combo.findData(cur)
                if idx >= 0:
                    self.subj_combo.setCurrentIndex(idx)
        finally:
            self.subj_combo.blockSignals(False)

        self._items = self._ctx.mindmap_service.list_mindmaps(
            self._ctx.workspace_id, subject_id=self.subj_combo.currentData()
        )
        self._populate_table()

    def _populate_table(self) -> None:
        norm_q = normalize_vi_search(self.search_edit.text())
        rows = [
            m
            for m in self._items
            if not norm_q or norm_q in normalize_vi_search(f"{m.title} {m.subject_name}")
        ]
        self.table.setUpdatesEnabled(False)
        try:
            self.table.setRowCount(len(rows))
            for idx, m in enumerate(rows):
                t_item = QTableWidgetItem(m.title)
                t_item.setData(Qt.ItemDataRole.UserRole, m.id)
                self.table.setItem(idx, 0, t_item)
                self.table.setItem(idx, 1, QTableWidgetItem(m.subject_name))
                self.table.setItem(idx, 2, QTableWidgetItem(str(m.node_count)))
                self.table.setItem(idx, 3, QTableWidgetItem(get_mindmap_theme(m.theme_id).name))
                self.table.setItem(idx, 4, QTableWidgetItem(m.updated_at_text))
        finally:
            self.table.setUpdatesEnabled(True)

    def _selected_id(self) -> str | None:
        row = self.table.currentRow()
        if row < 0:
            return None
        item = self.table.item(row, 0)
        return str(item.data(Qt.ItemDataRole.UserRole)) if item else None

    def _open_selected(self) -> None:
        mid = self._selected_id()
        if mid:
            self._ctx.event_bus.open_mindmap_requested.emit(mid)

    def _duplicate_selected(self) -> None:
        mid = self._selected_id()
        if mid:
            dup = self._ctx.mindmap_service.duplicate_mindmap(mid)
            self._ctx.event_bus.mindmap_changed.emit(dup.id)
            self.refresh_data()

    def _history_selected(self) -> None:
        mid = self._selected_id()
        if mid:
            dlg = VersionHistoryDialog(self._ctx.mindmap_service, mid, self)
            dlg.exec()
            if dlg.restored:
                self._ctx.event_bus.mindmap_changed.emit(mid)
                self.refresh_data()

    def _delete_selected(self) -> None:
        mid = self._selected_id()
        if mid and QMessageBox.question(self, "Xóa Mindmap", "Bạn chắc chắn muốn xóa Mindmap này?") == QMessageBox.StandardButton.Yes:
            self._ctx.mindmap_service.delete_mindmap(mid)
            self._ctx.event_bus.mindmap_changed.emit("")
            self.refresh_data()

    def create_mindmap_dialog(self) -> None:
        subjects = [
            (s.id, f"{s.icon} {s.name}")
            for s in self._ctx.subject_service.list_subject_overviews(self._ctx.workspace_id)
        ]
        dlg = CreateMindmapDialog(
            self,
            subjects=subjects,
            default_theme_id=self._ctx.config.get("default_mindmap_theme", "ocean_blue"),
        )
        if dlg.exec() == CreateMindmapDialog.DialogCode.Accepted:
            vals = dlg.values()
            mm = self._ctx.mindmap_service.create_mindmap(
                self._ctx.workspace_id,
                vals["title"],
                subject_id=vals["subject_id"],
                theme_id=vals["theme_id"],
                root_summary=vals["root_summary"],
            )
            self._ctx.event_bus.mindmap_changed.emit(mm.id)
            self._ctx.event_bus.open_mindmap_requested.emit(mm.id)

    def _create_from_template(self) -> None:
        dlg = TemplateGalleryDialog(self._ctx, self)
        if dlg.exec() == TemplateGalleryDialog.DialogCode.Accepted and dlg.created_mindmap_id:
            self._ctx.event_bus.open_mindmap_requested.emit(dlg.created_mindmap_id)

    def _open_ai_import(self) -> None:
        dlg = AIStudioDialog(self._ctx, self, start_tab=0)
        if dlg.exec() == AIStudioDialog.DialogCode.Accepted and dlg.imported_mindmap_id:
            self._ctx.event_bus.open_mindmap_requested.emit(dlg.imported_mindmap_id)

    def _open_compare(self) -> None:
        dlg = CompareMindmapsDialog(self._ctx, self)
        dlg.exec()

    def _export_selected(self) -> None:
        mid = self._selected_id()
        if mid:
            dlg = ExportStudioDialog(self._ctx, mid, parent=self)
            dlg.exec()
