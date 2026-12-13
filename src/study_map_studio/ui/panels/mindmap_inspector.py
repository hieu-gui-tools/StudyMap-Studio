"""Right Inspector Panel for editing selected Mindmap Node properties, children & sources."""

from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QFrame,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QPlainTextEdit,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from study_map_studio.core.constants import NODE_ICONS, SUBJECT_COLORS
from study_map_studio.mindmap.engine import MindmapDocumentController
from study_map_studio.services.mindmap_service import SourceRefData
from study_map_studio.ui.widgets.adaptive_button import AdaptivePushButton


class MindmapInspectorPanel(QFrame):
    """Collapsible right panel to inspect and edit the currently selected node."""

    add_child_requested = Signal(str)
    add_sibling_requested = Signal(str)
    delete_node_requested = Signal(str)
    convert_to_topic_requested = Signal(str)
    source_added = Signal(str, str, str)  # node_id, title, page_ref
    source_removed = Signal(str)  # source_id
    select_node_requested = Signal(str)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("SectionCard")
        self.setMinimumWidth(290)
        self.setMaximumWidth(400)

        self._ctrl: MindmapDocumentController | None = None
        self._node_id: str | None = None
        self._sources: list[SourceRefData] = []
        self._syncing = False

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        outer.addWidget(scroll, 1)

        body = QWidget()
        layout = QVBoxLayout(body)
        layout.setContentsMargins(14, 12, 14, 14)
        layout.setSpacing(10)
        scroll.setWidget(body)

        hdr = QLabel("📝 Chi tiết Node")
        hdr.setObjectName("sectionTitle")
        layout.addWidget(hdr)

        self.badge_lbl = QLabel("Chọn một node trên sơ đồ")
        self.badge_lbl.setObjectName("badgePill")
        layout.addWidget(self.badge_lbl)

        # Quick action buttons
        act_row = QHBoxLayout()
        act_row.setSpacing(6)
        self.add_child_btn = AdaptivePushButton("➕ Ý con\n(Tab)")
        self.add_child_btn.setObjectName("primaryBtn")
        self.add_child_btn.clicked.connect(
            lambda: self._node_id and self.add_child_requested.emit(self._node_id)
        )
        self.add_sibling_btn = AdaptivePushButton("↳ Cùng cấp\n(Enter)")
        self.add_sibling_btn.clicked.connect(
            lambda: self._node_id and self.add_sibling_requested.emit(self._node_id)
        )
        act_row.addWidget(self.add_child_btn)
        act_row.addWidget(self.add_sibling_btn)
        layout.addLayout(act_row)

        layout.addWidget(QLabel("Tiêu đề Node:"))
        self.title_edit = QLineEdit()
        self.title_edit.editingFinished.connect(self._commit_text_fields)
        layout.addWidget(self.title_edit)

        layout.addWidget(QLabel("Mô tả ngắn (hiển thị trên Mindmap):"))
        self.summary_edit = QPlainTextEdit()
        self.summary_edit.setMaximumHeight(68)
        self.summary_edit.setPlaceholderText("1–2 câu ngắn gọn, dễ nhớ...")
        layout.addWidget(self.summary_edit)

        layout.addWidget(QLabel("Giải thích chi tiết / Công thức / Ví dụ:"))
        self.detail_edit = QPlainTextEdit()
        self.detail_edit.setMaximumHeight(110)
        self.detail_edit.setPlaceholderText("Nội dung học thuật chuyên sâu...")
        layout.addWidget(self.detail_edit)

        layout.addWidget(QLabel("Từ khóa (cách nhau bằng dấu phẩy):"))
        self.keywords_edit = QLineEdit()
        self.keywords_edit.setPlaceholderText("hô hấp, thông khí, áp suất âm")
        self.keywords_edit.editingFinished.connect(self._commit_text_fields)
        layout.addWidget(self.keywords_edit)

        layout.addWidget(QLabel("Ghi chú cá nhân:"))
        self.notes_edit = QPlainTextEdit()
        self.notes_edit.setMaximumHeight(70)
        layout.addWidget(self.notes_edit)

        apply_txt_btn = QPushButton("✓ Áp dụng nội dung Node")
        apply_txt_btn.setObjectName("primaryBtn")
        apply_txt_btn.clicked.connect(self._commit_text_fields)
        layout.addWidget(apply_txt_btn)

        # Appearance (Icon, Color, Bookmark)
        style_row = QHBoxLayout()
        style_row.addWidget(QLabel("Icon:"))
        self.icon_combo = QComboBox()
        for ic in NODE_ICONS:
            self.icon_combo.addItem(ic if ic else "(Không)", ic)
        self.icon_combo.currentIndexChanged.connect(self._on_style_changed)
        style_row.addWidget(self.icon_combo)

        style_row.addWidget(QLabel("Màu:"))
        self.color_combo = QComboBox()
        self.color_combo.addItem("(Theo nhánh)", None)
        for col in SUBJECT_COLORS:
            self.color_combo.addItem(f"● {col}", col)
        self.color_combo.currentIndexChanged.connect(self._on_style_changed)
        style_row.addWidget(self.color_combo)
        layout.addLayout(style_row)

        self.bookmark_chk = QCheckBox("⭐ Đánh dấu kiến thức quan trọng")
        self.bookmark_chk.toggled.connect(self._on_style_changed)
        layout.addWidget(self.bookmark_chk)

        # Children list + reorder
        layout.addWidget(QLabel("Danh sách ý con trực tiếp:"))
        self.children_list = QListWidget()
        self.children_list.setMaximumHeight(110)
        self.children_list.itemDoubleClicked.connect(self._on_child_clicked)
        layout.addWidget(self.children_list)

        ch_btns = QHBoxLayout()
        self.move_up_btn = QPushButton("⬆ Lên")
        self.move_up_btn.clicked.connect(lambda: self._reorder_selected_child(-1))
        self.move_down_btn = QPushButton("⬇ Xuống")
        self.move_down_btn.clicked.connect(lambda: self._reorder_selected_child(1))
        ch_btns.addWidget(self.move_up_btn)
        ch_btns.addWidget(self.move_down_btn)
        layout.addLayout(ch_btns)

        # Source References
        src_hdr = QHBoxLayout()
        src_hdr.addWidget(QLabel("Nguồn tham khảo:"))
        src_hdr.addStretch(1)
        add_src_btn = QPushButton("+ Nguồn")
        add_src_btn.clicked.connect(self._add_source_dialog)
        del_src_btn = QPushButton("Xóa")
        del_src_btn.clicked.connect(self._remove_selected_source)
        src_hdr.addWidget(add_src_btn)
        src_hdr.addWidget(del_src_btn)
        layout.addLayout(src_hdr)

        self.sources_list = QListWidget()
        self.sources_list.setMaximumHeight(88)
        layout.addWidget(self.sources_list)

        # Convert & Delete
        bottom_row = QHBoxLayout()
        self.convert_btn = AdaptivePushButton("🧭 Chuyển thành\nChủ đề mới")
        self.convert_btn.clicked.connect(
            lambda: self._node_id and self.convert_to_topic_requested.emit(self._node_id)
        )
        self.delete_btn = AdaptivePushButton("🗑 Xóa nhánh\n(Del)")
        self.delete_btn.setObjectName("dangerBtn")
        self.delete_btn.clicked.connect(
            lambda: self._node_id and self.delete_node_requested.emit(self._node_id)
        )
        bottom_row.addWidget(self.convert_btn)
        bottom_row.addWidget(self.delete_btn)
        layout.addLayout(bottom_row)
        layout.addStretch(1)

    def focus_title(self) -> None:
        self.title_edit.setFocus()
        self.title_edit.selectAll()

    def bind(
        self,
        controller: MindmapDocumentController,
        sources: list[SourceRefData],
    ) -> None:
        self._ctrl = controller
        self._sources = sources
        self.refresh()

    def set_sources(self, sources: list[SourceRefData]) -> None:
        self._sources = sources
        self._refresh_sources()

    def refresh(self) -> None:
        if self._ctrl is None:
            return
        nid = self._ctrl.view_state.selected_node_id or self._ctrl.root_id
        self._node_id = nid
        nd = self._ctrl.nodes.get(nid)
        if nd is None:
            return

        is_root = nid == self._ctrl.root_id
        c_cnt = self._ctrl.child_count(nid)
        self.badge_lbl.setText(
            f"{'Root Node' if is_root else f'Cấp {nd.depth}'} • {c_cnt} ý con"
        )

        self._syncing = True
        try:
            self.title_edit.setText(nd.title)
            self.summary_edit.setPlainText(nd.summary)
            self.detail_edit.setPlainText(nd.detail)
            self.keywords_edit.setText(", ".join(nd.keywords))
            self.notes_edit.setPlainText(nd.notes)

            idx_ic = self.icon_combo.findData(nd.icon or "")
            self.icon_combo.setCurrentIndex(idx_ic if idx_ic >= 0 else 0)

            idx_col = self.color_combo.findData(nd.color)
            self.color_combo.setCurrentIndex(idx_col if idx_col >= 0 else 0)

            self.bookmark_chk.setChecked(nd.is_bookmarked)

            self.add_sibling_btn.setEnabled(not is_root)
            self.convert_btn.setEnabled(not is_root)
            self.delete_btn.setEnabled(not is_root)

            self.children_list.clear()
            for ch in self._ctrl.children_of(nid):
                item = QListWidgetItem(f"{ch.title} ({self._ctrl.child_count(ch.id)})")
                item.setData(Qt.ItemDataRole.UserRole, ch.id)
                self.children_list.addItem(item)
        finally:
            self._syncing = False

        self._refresh_sources()

    def _refresh_sources(self) -> None:
        self.sources_list.clear()
        if not self._node_id:
            return
        for s in self._sources:
            if s.node_id in (self._node_id, None):
                page_txt = f" — tr. {s.page_ref}" if s.page_ref else ""
                item = QListWidgetItem(f"📎 {s.source_title}{page_txt}")
                item.setData(Qt.ItemDataRole.UserRole, s.id)
                self.sources_list.addItem(item)

    def _commit_text_fields(self) -> None:
        if self._syncing or self._ctrl is None or not self._node_id:
            return
        if self._node_id not in self._ctrl.nodes:
            return
        title = self.title_edit.text().strip()
        if not title:
            return
        keywords = [k.strip() for k in self.keywords_edit.text().split(",") if k.strip()]
        self._ctrl.edit_node(
            self._node_id,
            {
                "title": title,
                "summary": self.summary_edit.toPlainText().strip(),
                "detail": self.detail_edit.toPlainText().strip(),
                "keywords": keywords,
                "notes": self.notes_edit.toPlainText().strip(),
            },
            text="Cập nhật nội dung node",
        )

    def _on_style_changed(self) -> None:
        if self._syncing or self._ctrl is None or not self._node_id:
            return
        if self._node_id not in self._ctrl.nodes:
            return
        icon = self.icon_combo.currentData() or None
        color = self.color_combo.currentData() or None
        self._ctrl.edit_node(
            self._node_id,
            {
                "icon": icon,
                "color": color,
                "is_bookmarked": self.bookmark_chk.isChecked(),
            },
            text="Đổi hiển thị node",
        )

    def _on_child_clicked(self, item: QListWidgetItem) -> None:
        cid = item.data(Qt.ItemDataRole.UserRole)
        if cid:
            self.select_node_requested.emit(str(cid))

    def _reorder_selected_child(self, delta: int) -> None:
        if self._ctrl is None:
            return
        item = self.children_list.currentItem()
        if item is None:
            return
        cid = item.data(Qt.ItemDataRole.UserRole)
        if cid:
            self._ctrl.move_child_order(str(cid), delta)

    def _add_source_dialog(self) -> None:
        if not self._node_id:
            return
        title, ok = QInputDialog.getText(self, "Thêm nguồn tham khảo", "Tên sách / tài liệu:")
        if not ok or not title.strip():
            return
        page, ok_p = QInputDialog.getText(self, "Số trang / Chương", "Trang hoặc chương (tùy chọn):")
        if not ok_p:
            page = ""
        self.source_added.emit(self._node_id, title.strip(), page.strip())

    def _remove_selected_source(self) -> None:
        item = self.sources_list.currentItem()
        if item is None:
            return
        sid = item.data(Qt.ItemDataRole.UserRole)
        if sid:
            self.source_removed.emit(str(sid))
