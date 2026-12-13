"""Left Navigation Panel for Mindmap Workspace (Outline Switcher + Live Node Tree)."""

from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QComboBox,
    QFrame,
    QLabel,
    QTreeWidget,
    QTreeWidgetItem,
    QVBoxLayout,
    QWidget,
)

from study_map_studio.mindmap.engine import MindmapDocumentController
from study_map_studio.services.mindmap_service import MindmapSummaryItem


class MindmapNavPanel(QFrame):
    """Collapsible left panel showing Mindmap switcher and live node outline tree."""

    mindmap_switch_requested = Signal(str)  # mindmap_id
    node_focus_requested = Signal(str)  # node_id

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("SectionCard")
        self.setMinimumWidth(220)
        self.setMaximumWidth(340)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(12, 12, 12, 12)
        layout.setSpacing(8)

        title = QLabel("🧭 Điều hướng Mindmap")
        title.setObjectName("sectionTitle")
        layout.addWidget(title)

        self.mm_combo = QComboBox()
        self.mm_combo.setToolTip("Chuyển nhanh giữa các Mindmap đã tạo")
        self.mm_combo.currentIndexChanged.connect(self._on_mm_combo_changed)
        layout.addWidget(self.mm_combo)

        self.meta_lbl = QLabel("Chưa mở Mindmap")
        self.meta_lbl.setObjectName("mutedLabel")
        self.meta_lbl.setWordWrap(True)
        layout.addWidget(self.meta_lbl)

        tree_lbl = QLabel("Cây cấu trúc Node")
        tree_lbl.setObjectName("sectionTitle")
        layout.addWidget(tree_lbl)

        self.node_tree = QTreeWidget()
        self.node_tree.setHeaderHidden(True)
        self.node_tree.itemClicked.connect(self._on_tree_clicked)
        layout.addWidget(self.node_tree, 1)

        self._updating_combo = False

    def set_mindmaps_list(self, items: list[MindmapSummaryItem], active_id: str) -> None:
        self._updating_combo = True
        self.mm_combo.blockSignals(True)
        try:
            self.mm_combo.clear()
            for it in items:
                self.mm_combo.addItem(f"{it.title} ({it.node_count})", it.id)
            idx = self.mm_combo.findData(active_id)
            if idx >= 0:
                self.mm_combo.setCurrentIndex(idx)
        finally:
            self.mm_combo.blockSignals(False)
            self._updating_combo = False

    def sync_from_controller(self, ctrl: MindmapDocumentController, subject_label: str = "") -> None:
        total_nodes = len(ctrl.nodes)
        max_depth = max((n.depth for n in ctrl.nodes.values()), default=0)
        self.meta_lbl.setText(
            f"{subject_label}\nTổng: {total_nodes} nodes • Độ sâu tối đa: {max_depth}"
            if subject_label
            else f"Tổng: {total_nodes} nodes • Độ sâu tối đa: {max_depth}"
        )

        self.node_tree.blockSignals(True)
        self.node_tree.setUpdatesEnabled(False)
        try:
            self.node_tree.clear()
            if not ctrl.root_id or ctrl.root_id not in ctrl.nodes:
                return

            selected_id = ctrl.view_state.selected_node_id
            selected_item: QTreeWidgetItem | None = None

            def add_branch(parent_item: QTreeWidgetItem | None, nid: str) -> None:
                nonlocal selected_item
                nd = ctrl.nodes[nid]
                cnt = ctrl.child_count(nid)
                suffix = f" ({cnt})" if cnt > 0 else ""
                label = f"{nd.icon} {nd.title}{suffix}".strip() if nd.icon else f"{nd.title}{suffix}"
                item = QTreeWidgetItem([label])
                item.setData(0, Qt.ItemDataRole.UserRole, nid)
                if parent_item is None:
                    self.node_tree.addTopLevelItem(item)
                else:
                    parent_item.addChild(item)
                if nid == selected_id:
                    selected_item = item
                for ch in ctrl.children_of(nid):
                    add_branch(item, ch.id)

            add_branch(None, ctrl.root_id)
            self.node_tree.expandAll()
            if selected_item is not None:
                self.node_tree.setCurrentItem(selected_item)
        finally:
            self.node_tree.setUpdatesEnabled(True)
            self.node_tree.blockSignals(False)

    def _on_mm_combo_changed(self, idx: int) -> None:
        if self._updating_combo or idx < 0:
            return
        mid = self.mm_combo.itemData(idx)
        if mid:
            self.mindmap_switch_requested.emit(str(mid))

    def _on_tree_clicked(self, item: QTreeWidgetItem, _col: int) -> None:
        nid = item.data(0, Qt.ItemDataRole.UserRole)
        if nid:
            self.node_focus_requested.emit(str(nid))
