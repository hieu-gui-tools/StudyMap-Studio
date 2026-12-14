"""Mindmap Workspace Page: Progressive Horizontal Mindmap Toolbar, Canvas, Nav & Inspector."""

from __future__ import annotations

from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtWidgets import (
    QComboBox,
    QFrame,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QSplitter,
    QVBoxLayout,
    QWidget,
)

from study_map_studio.mindmap.canvas import MindmapCanvasView
from study_map_studio.mindmap.engine import MindmapDocumentController
from study_map_studio.mindmap.scene import MindmapScene
from study_map_studio.mindmap.themes import MINDMAP_THEMES
from study_map_studio.services.mindmap_service import SourceRefData
from study_map_studio.ui.context import AppContext
from study_map_studio.ui.dialogs.ai_studio_dialog import AIStudioDialog
from study_map_studio.ui.dialogs.export_studio_dialog import ExportStudioDialog
from study_map_studio.ui.dialogs.mindmap_dialogs import CreateMindmapDialog, VersionHistoryDialog
from study_map_studio.ui.dialogs.theme_studio_dialog import ThemeStudioDialog
from study_map_studio.ui.panels.mindmap_inspector import MindmapInspectorPanel
from study_map_studio.ui.panels.mindmap_nav_panel import MindmapNavPanel
from study_map_studio.ui.widgets.empty_state import EmptyStateWidget


class MindmapWorkspacePage(QWidget):
    """Full Mindmap editing & progressive study workspace."""

    fullscreen_toggled = Signal(bool)

    def __init__(self, ctx: AppContext, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._ctx = ctx
        self.setObjectName("mindmapPage")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)

        self.controller = MindmapDocumentController(self)
        self.scene = MindmapScene(self.controller, self)
        self.canvas = MindmapCanvasView(self.scene, self)

        self._sources: list[SourceRefData] = []
        self._search_matches: list[str] = []
        self._search_idx = -1
        self._is_fullscreen = False
        self._syncing_controls = False

        self._autosave_timer = QTimer(self)
        self._autosave_timer.setSingleShot(True)
        self._autosave_timer.timeout.connect(self.save_current_mindmap)

        outer = QVBoxLayout(self)
        outer.setContentsMargins(12, 10, 12, 10)
        outer.setSpacing(8)

        # Toolbar Row 1: Primary editing, progressive levels, and panels
        tb_card = QFrame()
        tb_card.setObjectName("HeaderBar")
        tb_outer = QVBoxLayout(tb_card)
        tb_outer.setContentsMargins(10, 8, 10, 8)
        tb_outer.setSpacing(6)

        def _make_icon_btn(
            symbol: str,
            tooltip: str,
            *,
            object_name: str = "",
            checkable: bool = False,
            checked: bool = False,
        ) -> QPushButton:
            btn = QPushButton(symbol)
            btn.setProperty("compactIcon", True)
            btn.setToolTip(tooltip)
            btn.setFixedHeight(30)
            btn.setMinimumWidth(32)
            if object_name:
                btn.setObjectName(object_name)
            if checkable:
                btn.setCheckable(True)
                btn.setChecked(checked)
            return btn

        def _make_sep() -> QFrame:
            sep = QFrame()
            sep.setObjectName("ToolbarSep")
            sep.setFixedHeight(20)
            return sep

        row1 = QHBoxLayout()
        row1.setSpacing(4)

        self.save_btn = _make_icon_btn("💾", "Lưu Mindmap (Ctrl+S)", object_name="primaryBtn")
        self.save_btn.clicked.connect(self.save_current_mindmap)
        self.save_status_lbl = QLabel("Đã lưu")
        self.save_status_lbl.setObjectName("badgePill")

        self.undo_btn = _make_icon_btn("↶", "Hoàn tác (Ctrl+Z)")
        self.undo_btn.clicked.connect(self.controller.undo_stack.undo)
        self.redo_btn = _make_icon_btn("↷", "Làm lại (Ctrl+Y)")
        self.redo_btn.clicked.connect(self.controller.undo_stack.redo)

        self.add_child_btn = _make_icon_btn("➕", "Thêm ý con cho node đang chọn (Tab)")
        self.add_child_btn.clicked.connect(lambda: self._add_child_for_selected())
        self.add_sib_btn = _make_icon_btn("↳", "Thêm ý cùng cấp (Enter)")
        self.add_sib_btn.clicked.connect(lambda: self._add_sibling_for_selected())
        self.del_btn = _make_icon_btn("🗑", "Xóa node đang chọn (Delete)", object_name="dangerBtn")
        self.del_btn.clicked.connect(lambda: self._delete_selected_node())

        # Progressive expansion buttons
        self.col_all_btn = _make_icon_btn("⊟", "Thu gọn tất cả về Root")
        self.col_all_btn.clicked.connect(self.controller.collapse_all)
        self.l1_btn = _make_icon_btn("1", "Mở rộng đến Cấp 1")
        self.l1_btn.clicked.connect(lambda: self.controller.expand_to_level(1))
        self.l2_btn = _make_icon_btn("2", "Mở rộng đến Cấp 2")
        self.l2_btn.clicked.connect(lambda: self.controller.expand_to_level(2))
        self.l3_btn = _make_icon_btn("3", "Mở rộng đến Cấp 3")
        self.l3_btn.clicked.connect(lambda: self.controller.expand_to_level(3))
        self.l4_btn = _make_icon_btn("4", "Mở rộng đến Cấp 4")
        self.l4_btn.clicked.connect(lambda: self.controller.expand_to_level(4))
        self.exp_all_btn = _make_icon_btn("⊞", "Mở rộng tất cả các tầng")
        self.exp_all_btn.clicked.connect(self.controller.expand_all)
        self.next_lvl_btn = _make_icon_btn(
            "+1", "Mở rộng thêm 1 tầng tiếp theo", object_name="primaryBtn"
        )
        self.next_lvl_btn.clicked.connect(self.controller.expand_next_level)

        self.exp_branch_btn = _make_icon_btn("🌿", "Mở rộng toàn bộ nhánh đang chọn")
        self.exp_branch_btn.clicked.connect(lambda: self._expand_selected_branch())
        self.col_branch_btn = _make_icon_btn("📦", "Thu gọn nhánh đang chọn")
        self.col_branch_btn.clicked.connect(lambda: self._collapse_selected_branch())
        self.auto_layout_btn = _make_icon_btn(
            "◫", "Auto Layout — Sắp xếp lại sơ đồ tự động không chồng lấn"
        )
        self.auto_layout_btn.clicked.connect(self._reset_auto_layout)

        for w in (
            self.save_btn,
            self.save_status_lbl,
            self.undo_btn,
            self.redo_btn,
            _make_sep(),
            self.add_child_btn,
            self.add_sib_btn,
            self.del_btn,
            _make_sep(),
            self.col_all_btn,
            self.l1_btn,
            self.l2_btn,
            self.l3_btn,
            self.l4_btn,
            self.exp_all_btn,
            self.next_lvl_btn,
            _make_sep(),
            self.exp_branch_btn,
            self.col_branch_btn,
            self.auto_layout_btn,
        ):
            row1.addWidget(w)
        row1.addStretch(1)
        tb_outer.addLayout(row1)

        # Toolbar Row 2: View, Zoom, Theme, Search, History, Export, Panels
        row2 = QHBoxLayout()
        row2.setSpacing(4)

        self.fit_btn = _make_icon_btn("⛶", "Vừa màn hình (Fit to Screen)")
        self.fit_btn.clicked.connect(self.canvas.fit_to_screen)
        self.center_root_btn = _make_icon_btn("⌖", "Đưa Root về giữa màn hình")
        self.center_root_btn.clicked.connect(self.canvas.center_root)
        self.zoom_out_btn = _make_icon_btn("－", "Thu nhỏ (Zoom Out)")
        self.zoom_out_btn.clicked.connect(self.canvas.zoom_out)
        self.zoom_lbl = QLabel("100%")
        self.zoom_lbl.setMinimumWidth(40)
        self.zoom_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.zoom_in_btn = _make_icon_btn("＋", "Phóng to (Zoom In)")
        self.zoom_in_btn.clicked.connect(self.canvas.zoom_in)
        self.reset_zoom_btn = _make_icon_btn("1:1", "Đặt lại tỉ lệ hiển thị 100%")
        self.reset_zoom_btn.clicked.connect(self.canvas.reset_view)

        self.theme_combo = QComboBox()
        self.theme_combo.setMaximumWidth(145)
        self.theme_combo.setToolTip("Theme Mindmap toàn cục")
        for tid, th in MINDMAP_THEMES.items():
            self.theme_combo.addItem(th.name, tid)
        self.theme_combo.currentIndexChanged.connect(self._on_theme_combo)

        self.conn_combo = QComboBox()
        self.conn_combo.setMaximumWidth(120)
        self.conn_combo.setToolTip("Kiểu đường nối giữa các node")
        self.conn_combo.addItem("〰 Bezier", "bezier")
        self.conn_combo.addItem("┐ Vuông góc", "orthogonal")
        self.conn_combo.currentIndexChanged.connect(self._on_connector_combo)

        self.find_btn = _make_icon_btn(
            "🔍", "Tìm kiếm node trên sơ đồ (Ctrl+F)", checkable=True
        )
        self.find_btn.toggled.connect(self._toggle_find_bar)

        self.minimap_btn = _make_icon_btn(
            "🗺", "Bật / tắt bản đồ thu nhỏ (Mini-Map)", checkable=True, checked=True
        )
        self.minimap_btn.toggled.connect(self.canvas.set_minimap_visible)

        self.history_btn = _make_icon_btn("🕒", "Lịch sử phiên bản Mindmap")
        self.history_btn.clicked.connect(self._open_version_history)

        self.theme_studio_btn = _make_icon_btn(
            "🎨", "Mở Theme Studio (tùy chỉnh màu sắc, font, kiểu node)"
        )
        self.theme_studio_btn.clicked.connect(self._open_theme_studio)

        self.ai_import_btn = _make_icon_btn("🤖", "AI Prompt Generator & Import JSON")
        self.ai_import_btn.clicked.connect(self._open_ai_studio)

        self.save_tpl_btn = _make_icon_btn(
            "🧩", "Lưu Mindmap hiện tại thành Mẫu (Template)"
        )
        self.save_tpl_btn.clicked.connect(self._save_as_template)

        self.export_btn = _make_icon_btn(
            "📤",
            "Xuất Mindmap (PNG, SVG, PDF, Word, JSON)",
            object_name="successBtn",
        )
        self.export_btn.clicked.connect(self._open_export_studio)

        self.left_toggle_btn = _make_icon_btn(
            "◧", "Hiện / ẩn bảng Cây điều hướng bên trái", checkable=True, checked=True
        )
        self.left_toggle_btn.toggled.connect(lambda v: self.nav_panel.setVisible(v))

        self.right_toggle_btn = _make_icon_btn(
            "◨", "Hiện / ẩn bảng Inspector chi tiết bên phải", checkable=True, checked=True
        )
        self.right_toggle_btn.toggled.connect(lambda v: self.inspector_panel.setVisible(v))

        self.fullscreen_btn = _make_icon_btn(
            "🖵", "Bật / tắt chế độ Toàn màn hình", checkable=True
        )
        self.fullscreen_btn.toggled.connect(self._on_fullscreen_toggled)

        for w in (
            self.fit_btn,
            self.center_root_btn,
            self.zoom_out_btn,
            self.zoom_lbl,
            self.zoom_in_btn,
            self.reset_zoom_btn,
            _make_sep(),
            self.theme_combo,
            self.conn_combo,
            _make_sep(),
            self.find_btn,
            self.minimap_btn,
            self.history_btn,
            self.theme_studio_btn,
            self.ai_import_btn,
            self.save_tpl_btn,
            self.export_btn,
            _make_sep(),
            self.left_toggle_btn,
            self.right_toggle_btn,
            self.fullscreen_btn,
        ):
            row2.addWidget(w)
        row2.addStretch(1)
        tb_outer.addLayout(row2)
        outer.addWidget(tb_card)

        # Collapsible Inline Search Bar (Ctrl+F)
        self.find_bar = QFrame()
        self.find_bar.setObjectName("SubCard")
        self.find_bar.setVisible(False)
        fb_lay = QHBoxLayout(self.find_bar)
        fb_lay.setContentsMargins(10, 6, 10, 6)
        fb_lay.setSpacing(6)
        self.find_input = QLineEdit()
        self.find_input.setPlaceholderText("Tìm node trong Mindmap (hỗ trợ tiếng Việt không dấu)...")
        self.find_input.textChanged.connect(self._run_canvas_search)
        self.find_count_lbl = QLabel("0/0")
        prev_btn = QPushButton("◀ Trước")
        prev_btn.clicked.connect(lambda: self._step_search(-1))
        next_btn = QPushButton("Tiếp ▶")
        next_btn.clicked.connect(lambda: self._step_search(1))
        close_f_btn = QPushButton("✕")
        close_f_btn.clicked.connect(lambda: self.find_btn.setChecked(False))
        fb_lay.addWidget(QLabel("Tìm node:"))
        fb_lay.addWidget(self.find_input, 1)
        fb_lay.addWidget(self.find_count_lbl)
        fb_lay.addWidget(prev_btn)
        fb_lay.addWidget(next_btn)
        fb_lay.addWidget(close_f_btn)
        outer.addWidget(self.find_bar)

        # Empty banner when no mindmap is loaded
        self.empty_banner = EmptyStateWidget(
            "🗺",
            "Chưa có Mindmap nào được mở",
            "Tạo một Mindmap mới hoặc chọn từ Thư viện Mindmap / Bộ đề cương.",
            "➕ Tạo Mindmap mới",
        )
        self.empty_banner.action_clicked.connect(self.create_new_mindmap_dialog)
        outer.addWidget(self.empty_banner)

        # 3-Pane Splitter
        self.splitter = QSplitter(Qt.Orientation.Horizontal)
        self.nav_panel = MindmapNavPanel()
        self.inspector_panel = MindmapInspectorPanel()

        self.splitter.addWidget(self.nav_panel)
        self.splitter.addWidget(self.canvas)
        self.splitter.addWidget(self.inspector_panel)
        self.splitter.setSizes([240, 740, 320])
        outer.addWidget(self.splitter, 1)

        self._wire_signals()
        self._update_empty_state()

    def _wire_signals(self) -> None:
        self.scene.set_callbacks(
            {
                "select": self._on_node_selected_from_canvas,
                "toggle_expand": self.controller.toggle_expand,
                "moved": self.controller.commit_manual_move,
                "focus_title_editor": lambda _nid: self.inspector_panel.focus_title(),
                "add_child": self._add_child_for_node,
                "add_sibling": self._add_sibling_for_node,
                "expand_branch": self.controller.expand_branch,
                "collapse_branch": self.controller.collapse_branch,
                "duplicate": self.controller.duplicate_node,
                "copy": self.controller.copy_node,
                "paste": self.controller.paste_as_child,
                "can_paste": lambda: bool(self.controller._clipboard_subtree),
                "toggle_bookmark": self._toggle_bookmark_node,
                "convert_to_topic": self._convert_node_to_topic,
                "delete": self._delete_node,
            }
        )

        self.controller.structure_changed.connect(self._on_structure_changed)
        self.controller.selection_changed.connect(self._on_selection_changed)
        self.controller.dirty_changed.connect(self._on_dirty_changed)
        self.controller.undo_stack.canUndoChanged.connect(self.undo_btn.setEnabled)
        self.controller.undo_stack.canRedoChanged.connect(self.redo_btn.setEnabled)
        self.undo_btn.setEnabled(False)
        self.redo_btn.setEnabled(False)

        self.canvas.zoom_changed.connect(
            lambda z: self.zoom_lbl.setText(f"{int(round(z * 100))}%")
        )
        self.canvas.action_requested.connect(self._handle_canvas_shortcut)

        self.nav_panel.mindmap_switch_requested.connect(self.load_mindmap)
        self.nav_panel.node_focus_requested.connect(self._focus_node_from_nav)

        self.inspector_panel.add_child_requested.connect(self._add_child_for_node)
        self.inspector_panel.add_sibling_requested.connect(self._add_sibling_for_node)
        self.inspector_panel.delete_node_requested.connect(self._delete_node)
        self.inspector_panel.convert_to_topic_requested.connect(self._convert_node_to_topic)
        self.inspector_panel.source_added.connect(self._add_source)
        self.inspector_panel.source_removed.connect(self._remove_source)
        self.inspector_panel.select_node_requested.connect(self._focus_node_from_nav)

    def _update_empty_state(self) -> None:
        has_doc = bool(self.controller.mindmap_id and self.controller.root_id)
        self.empty_banner.setVisible(not has_doc)
        self.splitter.setVisible(has_doc)

    def refresh_mindmap_list(self) -> None:
        items = self._ctx.mindmap_service.list_mindmaps(self._ctx.workspace_id)
        self.nav_panel.set_mindmaps_list(items, self.controller.mindmap_id)
        if not self.controller.mindmap_id and items:
            last_id = self._ctx.config.get("last_opened_mindmap_id")
            target = next((m.id for m in items if m.id == last_id), items[0].id)
            self.load_mindmap(target)
        elif self.controller.mindmap_id and not self.controller.is_dirty:
            cur_item = next((m for m in items if m.id == self.controller.mindmap_id), None)
            if cur_item is not None and (
                cur_item.title != self.controller.title
                or cur_item.theme_id != self.controller.view_state.theme_id
            ):
                self.load_mindmap(self.controller.mindmap_id)

    def load_mindmap(self, mindmap_id: str) -> None:
        if not mindmap_id:
            return
        if self.controller.mindmap_id and self.controller.is_dirty and self.controller.mindmap_id != mindmap_id:
            self.save_current_mindmap()

        agg = self._ctx.mindmap_service.load_mindmap(mindmap_id)
        self._sources = agg.sources
        self.controller.load_document(
            agg.mindmap_id,
            agg.title,
            agg.status,
            agg.root_node_id,
            agg.nodes,
            agg.view_state,
        )
        self._ctx.config.set("last_opened_mindmap_id", mindmap_id, persist=True)

        self._syncing_controls = True
        try:
            t_idx = self.theme_combo.findData(agg.view_state.theme_id)
            if t_idx >= 0:
                self.theme_combo.setCurrentIndex(t_idx)
            c_idx = self.conn_combo.findData(agg.view_state.connector_style)
            if c_idx >= 0:
                self.conn_combo.setCurrentIndex(c_idx)
        finally:
            self._syncing_controls = False

        items = self._ctx.mindmap_service.list_mindmaps(self._ctx.workspace_id)
        self.nav_panel.set_mindmaps_list(items, mindmap_id)
        self.inspector_panel.bind(self.controller, self._sources)
        self._update_empty_state()

        self.canvas.resetTransform()
        self.canvas._zoom = 1.0
        self.canvas.apply_zoom(agg.view_state.zoom_level or 1.0)
        QTimer.singleShot(30, self.canvas.fit_to_screen)

    def save_current_mindmap(self) -> None:
        if not self.controller.mindmap_id or not self.controller.root_id:
            return
        self._autosave_timer.stop()
        self._ctx.mindmap_service.save_mindmap_state(
            self.controller.mindmap_id,
            self.controller.nodes,
            self.controller.root_id,
            self.controller.view_state,
        )
        self.controller.mark_clean()
        self.save_status_lbl.setText("Đã lưu")
        self._ctx.event_bus.mindmap_changed.emit(self.controller.mindmap_id)

    def flush_save(self) -> None:
        if self.controller.mindmap_id and self.controller.is_dirty:
            self.save_current_mindmap()

    def _on_dirty_changed(self, dirty: bool) -> None:
        if dirty:
            self.save_status_lbl.setText("Đang sửa...")
            interval = int(self._ctx.config.get("autosave_interval_ms", 2500))
            self._autosave_timer.start(max(600, interval))
        else:
            self.save_status_lbl.setText("Đã lưu")

    def _on_structure_changed(self) -> None:
        self.scene.rebuild()
        self.nav_panel.sync_from_controller(self.controller)
        self.inspector_panel.refresh()
        self.canvas.minimap.update()
        if self.controller.is_dirty:
            interval = int(self._ctx.config.get("autosave_interval_ms", 2500))
            self._autosave_timer.start(max(600, interval))

    def _on_selection_changed(self, node_id: str) -> None:
        self.scene.rebuild()
        self.nav_panel.sync_from_controller(self.controller)
        self.inspector_panel.refresh()

    def _on_node_selected_from_canvas(self, node_id: str) -> None:
        self.controller.select_node(node_id)

    def _focus_node_from_nav(self, node_id: str) -> None:
        self.controller.reveal_node(node_id)
        self.canvas.center_on_node(node_id)

    # --- Node Editing Helpers ---
    def _selected_or_root(self) -> str:
        sel = self.controller.view_state.selected_node_id
        if sel and sel in self.controller.nodes:
            return sel
        return self.controller.root_id

    def _add_child_for_selected(self) -> None:
        nid = self._selected_or_root()
        if nid:
            self._add_child_for_node(nid)

    def _add_child_for_node(self, parent_id: str) -> None:
        nd = self.controller.add_child_node(parent_id, title="Ý mới")
        if nd is not None:
            self.canvas.center_on_node(nd.id)
            self.inspector_panel.focus_title()

    def _add_sibling_for_selected(self) -> None:
        nid = self._selected_or_root()
        if nid:
            self._add_sibling_for_node(nid)

    def _add_sibling_for_node(self, node_id: str) -> None:
        nd = self.controller.add_sibling_node(node_id, title="Ý cùng cấp")
        if nd is not None:
            self.canvas.center_on_node(nd.id)
            self.inspector_panel.focus_title()

    def _delete_selected_node(self) -> None:
        nid = self._selected_or_root()
        if nid:
            self._delete_node(nid)

    def _delete_node(self, node_id: str) -> None:
        if node_id == self.controller.root_id:
            QMessageBox.information(self, "Không thể xóa Root", "Không thể xóa Root Node của sơ đồ.")
            return
        cnt = len(self.controller.descendants_of(node_id))
        if cnt > 0:
            ans = QMessageBox.question(
                self,
                "Xác nhận xóa nhánh",
                f"Node này đang chứa {cnt} node con bên trong. Bạn chắc chắn muốn xóa toàn bộ nhánh?",
            )
            if ans != QMessageBox.StandardButton.Yes:
                return
        self.controller.delete_node(node_id)

    def _toggle_bookmark_node(self, node_id: str) -> None:
        nd = self.controller.nodes.get(node_id)
        if nd is not None:
            self.controller.edit_node(
                node_id, {"is_bookmarked": not nd.is_bookmarked}, text="Đánh dấu node"
            )

    def _convert_node_to_topic(self, node_id: str) -> None:
        self.flush_save()
        try:
            topic, new_mm = self._ctx.mindmap_service.convert_node_to_topic(
                self.controller.mindmap_id, node_id
            )
        except Exception as exc:
            QMessageBox.warning(self, "Không thể chuyển đổi", str(exc))
            return
        self._ctx.event_bus.subjects_changed.emit()
        self._ctx.event_bus.mindmap_changed.emit(new_mm.id)
        QMessageBox.information(
            self,
            "Đã tạo Chủ đề mới",
            f"Đã chuyển nhánh thành Chủ đề '{topic.name}' kèm Mindmap riêng.",
        )
        self.load_mindmap(new_mm.id)

    def _expand_selected_branch(self) -> None:
        self.controller.expand_branch(self._selected_or_root())

    def _collapse_selected_branch(self) -> None:
        self.controller.collapse_branch(self._selected_or_root())

    def _reset_auto_layout(self) -> None:
        self.controller.reset_to_auto_layout()
        QTimer.singleShot(25, self.canvas.fit_to_screen)

    def _on_theme_combo(self, idx: int) -> None:
        if self._syncing_controls or idx < 0:
            return
        tid = str(self.theme_combo.itemData(idx))
        self.controller.set_theme(tid)
        self._ctx.config.set("default_mindmap_theme", tid, persist=True)
        self._ctx.mindmap_service.apply_theme_to_all(self._ctx.workspace_id, tid)
        self._ctx.event_bus.mindmap_changed.emit(self.controller.mindmap_id or "")

    def _on_connector_combo(self, idx: int) -> None:
        if self._syncing_controls or idx < 0:
            return
        style = str(self.conn_combo.itemData(idx))
        self.controller.set_connector_style(style)

    def _toggle_find_bar(self, visible: bool) -> None:
        self.find_bar.setVisible(visible)
        if visible:
            self.find_input.setFocus()
            self.find_input.selectAll()
        else:
            self._search_matches = []
            self._search_idx = -1
            self.find_count_lbl.setText("0/0")
            self.scene.set_search_highlights([], None)

    def _run_canvas_search(self, query: str) -> None:
        self._search_matches = self.controller.search_nodes(query)
        if not self._search_matches:
            self._search_idx = -1
            self.find_count_lbl.setText("0/0")
            self.scene.set_search_highlights([], None)
            return
        self._search_idx = 0
        self._highlight_current_search_hit()

    def _step_search(self, delta: int) -> None:
        if not self._search_matches:
            return
        self._search_idx = (self._search_idx + delta) % len(self._search_matches)
        self._highlight_current_search_hit()

    def _highlight_current_search_hit(self) -> None:
        active_id = self._search_matches[self._search_idx]
        self.find_count_lbl.setText(f"{self._search_idx + 1}/{len(self._search_matches)}")
        self.controller.reveal_node(active_id)
        self.scene.set_search_highlights(self._search_matches, active_id)
        self.canvas.center_on_node(active_id)

    def _add_source(self, node_id: str, title: str, page_ref: str) -> None:
        if not self.controller.mindmap_id:
            return
        src = self._ctx.mindmap_service.add_source_ref(
            self.controller.mindmap_id, node_id, title, page_ref=page_ref
        )
        self._sources.append(src)
        self.inspector_panel.set_sources(self._sources)

    def _remove_source(self, source_id: str) -> None:
        self._ctx.mindmap_service.delete_source_ref(source_id)
        self._sources = [s for s in self._sources if s.id != source_id]
        self.inspector_panel.set_sources(self._sources)

    def _open_version_history(self) -> None:
        if not self.controller.mindmap_id:
            return
        self.flush_save()
        dlg = VersionHistoryDialog(
            self._ctx.mindmap_service, self.controller.mindmap_id, self
        )
        dlg.exec()
        if dlg.restored:
            self.load_mindmap(self.controller.mindmap_id)

    def _on_fullscreen_toggled(self, checked: bool) -> None:
        self._is_fullscreen = checked
        if checked:
            self.left_toggle_btn.setChecked(False)
            self.right_toggle_btn.setChecked(False)
        else:
            self.left_toggle_btn.setChecked(True)
            self.right_toggle_btn.setChecked(True)
        self.fullscreen_toggled.emit(checked)

    def _handle_canvas_shortcut(self, action: str) -> None:
        if action == "add_child":
            self._add_child_for_selected()
        elif action == "add_sibling":
            self._add_sibling_for_selected()
        elif action == "delete_node":
            self._delete_selected_node()
        elif action == "copy_node":
            self.controller.copy_node(self._selected_or_root())
        elif action == "paste_node":
            self.controller.paste_as_child(self._selected_or_root())
        elif action == "undo":
            self.controller.undo_stack.undo()
        elif action == "redo":
            self.controller.undo_stack.redo()
        elif action == "find":
            self.find_btn.setChecked(True)
        elif action == "save":
            self.save_current_mindmap()

    def create_new_mindmap_dialog(self) -> None:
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
            self.load_mindmap(mm.id)

    def _open_theme_studio(self) -> None:
        if not self.controller.mindmap_id:
            return
        dlg = ThemeStudioDialog(self.controller, self)
        if dlg.exec() == ThemeStudioDialog.DialogCode.Accepted:
            tid = self.controller.view_state.theme_id
            self._ctx.config.set("default_mindmap_theme", tid, persist=True)
            self._ctx.mindmap_service.apply_theme_to_all(self._ctx.workspace_id, tid)
            self._ctx.event_bus.mindmap_changed.emit(self.controller.mindmap_id or "")
            self._syncing_controls = True
            try:
                t_idx = self.theme_combo.findData(tid)
                if t_idx >= 0:
                    self.theme_combo.setCurrentIndex(t_idx)
            finally:
                self._syncing_controls = False

    def _open_ai_studio(self) -> None:
        self.flush_save()
        dlg = AIStudioDialog(
            self._ctx,
            self,
            initial_topic=self.controller.title,
            target_mindmap_id=self.controller.mindmap_id or None,
            start_tab=1 if self.controller.mindmap_id else 0,
        )
        if dlg.exec() == AIStudioDialog.DialogCode.Accepted and dlg.imported_mindmap_id:
            self.load_mindmap(dlg.imported_mindmap_id)

    def _save_as_template(self) -> None:
        if not self.controller.mindmap_id:
            return
        self.flush_save()
        name, ok = QInputDialog.getText(
            self, "Lưu thành Mẫu Mindmap", "Tên mẫu:", text=self.controller.title
        )
        if ok and name.strip():
            self._ctx.template_service.save_mindmap_as_template(
                self.controller.mindmap_id, name.strip()
            )
            QMessageBox.information(self, "Đã lưu mẫu", f"Đã lưu '{name.strip()}' vào Thư viện Mẫu.")

    def _open_export_studio(self) -> None:
        if not self.controller.mindmap_id:
            return
        self.flush_save()
        dlg = ExportStudioDialog(
            self._ctx,
            self.controller.mindmap_id,
            selected_node_id=self.controller.view_state.selected_node_id,
            parent=self,
        )
        dlg.exec()
