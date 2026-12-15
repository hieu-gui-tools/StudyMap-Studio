"""Study Center Page: Progressive Study Mode, Hide & Reveal, Active Recall, Self-Rating & Notes."""

from __future__ import annotations

import copy
from typing import Any

from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtGui import QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QPushButton,
    QSplitter,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from study_map_studio.mindmap.canvas import MindmapCanvasView
from study_map_studio.mindmap.engine import MindmapDocumentController
from study_map_studio.mindmap.scene import MindmapScene
from study_map_studio.ui.context import AppContext
from study_map_studio.ui.widgets.adaptive_button import AdaptivePushButton
from study_map_studio.ui.widgets.page_header import PageHeaderBar
from study_map_studio.ui.widgets.professor_explainer_widget import ProfessorExplainerWidget
from study_map_studio.ui.widgets.scope_filter_bar import ScopeFilterBar
from study_map_studio.ui.widgets.structure_recall_widget import StructureRecallWidget


class StudyCenterPage(QWidget):
    """Interactive Mindmap Study Mode + Notes & Bookmarks hub."""

    open_search_requested = Signal()

    def __init__(self, ctx: AppContext, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._ctx = ctx
        self.setObjectName("studyCenterPage")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)

        self.controller = MindmapDocumentController(self)
        self.scene = MindmapScene(self.controller, self)
        self.canvas = MindmapCanvasView(self.scene, self)

        self._session_id: str | None = None
        self._elapsed_seconds = 0
        self._nodes_reviewed = 0
        self._masked_ids: set[str] = set()
        self._ratings: dict[str, str] = {}
        self._area_expanded = False
        self._filter_visible_pref = True
        self._recall_visible_pref = True
        self._restoring_state = False
        self._restored_workspace_id: str | None = None
        self._current_loaded_mindmap_id: str | None = None
        self._filtered_items = []
        self._study_timer = QTimer(self)
        self._study_timer.setInterval(1000)
        self._study_timer.timeout.connect(self._tick_timer)
        self._save_state_timer = QTimer(self)
        self._save_state_timer.setSingleShot(True)
        self._save_state_timer.setInterval(450)
        self._save_state_timer.timeout.connect(self.flush_study_state)

        outer = QVBoxLayout(self)
        self._outer_layout = outer
        outer.setContentsMargins(16, 12, 16, 12)
        outer.setSpacing(10)

        self.header = PageHeaderBar(
            title="Trung Tâm Học Tập & Tự Kiểm Tra (Active Recall)",
            subtitle="Học từng tầng, từng nhánh, Hide && Reveal và tự đánh giá mức độ ghi nhớ.",
            breadcrumb="StudyMap Studio  ›  Trung tâm Học tập",
        )
        self.header.search_requested.connect(self.open_search_requested.emit)
        outer.addWidget(self.header)

        self.filter_bar = ScopeFilterBar(self._ctx, self)
        self.filter_bar.filters_changed.connect(self._apply_filters)
        outer.addWidget(self.filter_bar)

        self.tabs = QTabWidget()
        self.tabs.currentChanged.connect(self._on_tab_changed)
        outer.addWidget(self.tabs, 1)

        # --- Tab 1: Interactive Mindmap Study Mode ---
        study_tab = QWidget()
        st_lay = QVBoxLayout(study_tab)
        self._study_tab_layout = st_lay
        st_lay.setContentsMargins(10, 10, 10, 10)
        st_lay.setSpacing(8)

        ctrl_card = QFrame()
        ctrl_card.setObjectName("SubCard")
        c_lay = QHBoxLayout(ctrl_card)
        c_lay.setContentsMargins(10, 8, 10, 8)
        c_lay.setSpacing(6)

        c_lay.addWidget(QLabel("Mindmap:"))
        self.prev_mm_btn = QPushButton("◀")
        self.prev_mm_btn.setToolTip("Chuyển nhanh về câu / Mindmap trước")
        self.prev_mm_btn.setFixedWidth(34)
        self.prev_mm_btn.clicked.connect(lambda: self._step_mindmap(-1))
        c_lay.addWidget(self.prev_mm_btn)

        self.mm_combo = QComboBox()
        self.mm_combo.setMinimumWidth(160)
        self.mm_combo.currentIndexChanged.connect(lambda _i: self._load_selected_mindmap())
        c_lay.addWidget(self.mm_combo, 1)

        self.next_mm_btn = QPushButton("▶")
        self.next_mm_btn.setToolTip("Chuyển nhanh sang câu / Mindmap tiếp theo")
        self.next_mm_btn.setFixedWidth(34)
        self.next_mm_btn.clicked.connect(lambda: self._step_mindmap(1))
        c_lay.addWidget(self.next_mm_btn)

        self.star_mm_btn = QPushButton("☆")
        self.star_mm_btn.setCheckable(True)
        self.star_mm_btn.setFixedWidth(36)
        self.star_mm_btn.setToolTip("Đánh dấu sao ★ câu quan trọng / khó để ôn riêng")
        self.star_mm_btn.clicked.connect(self._toggle_current_star)
        c_lay.addWidget(self.star_mm_btn)

        c_lay.addWidget(QLabel("Chế độ:"))
        self.mode_combo = QComboBox()
        for k, lbl in (
            ("progressive", "Mở rộng từng tầng (Progressive)"),
            ("hide_reveal", "Ẩn và Lộ ý (Hide && Reveal)"),
            ("active_recall", "Gợi nhớ chủ động (Active Recall)"),
            ("one_branch", "Tập trung từng nhánh (One Branch)"),
            ("one_level", "Từng cấp độ (One Level)"),
            ("focus", "Chế độ Tập trung (Focus Mode)"),
        ):
            self.mode_combo.addItem(lbl, k)
        self.mode_combo.currentIndexChanged.connect(
            lambda _i: self._apply_study_mode(user_triggered=True)
        )
        c_lay.addWidget(self.mode_combo)

        self.branch_combo = QComboBox()
        self.branch_combo.setVisible(False)
        self.branch_combo.currentIndexChanged.connect(lambda _i: self._apply_one_branch())
        c_lay.addWidget(self.branch_combo)

        self.timer_lbl = QLabel("⏱ 00:00")
        self.timer_lbl.setObjectName("badgePill")
        c_lay.addWidget(self.timer_lbl)

        self.session_btn = QPushButton("▶ Bắt đầu")
        self.session_btn.setToolTip("Bắt đầu hoặc kết thúc phiên học để lưu thời lượng học")
        self.session_btn.setObjectName("primaryBtn")
        self.session_btn.clicked.connect(self._toggle_session)
        c_lay.addWidget(self.session_btn)

        self.toggle_filter_btn = QPushButton("🔎 Lọc")
        self.toggle_filter_btn.setCheckable(True)
        self.toggle_filter_btn.setChecked(True)
        self.toggle_filter_btn.setToolTip("Hiện / ẩn thanh lọc Môn học, Chủ đề và Bộ đề cương")
        self.toggle_filter_btn.clicked.connect(self._on_toggle_filter_clicked)
        c_lay.addWidget(self.toggle_filter_btn)

        self.toggle_recall_btn = QPushButton("◨ Bảng nhớ")
        self.toggle_recall_btn.setCheckable(True)
        self.toggle_recall_btn.setChecked(True)
        self.toggle_recall_btn.setToolTip("Hiện / ẩn bảng Tự kiểm tra ghi nhớ bên phải")
        self.toggle_recall_btn.clicked.connect(self._on_toggle_recall_clicked)
        c_lay.addWidget(self.toggle_recall_btn)

        self.expand_area_btn = QPushButton("⛶ Mở rộng")
        self.expand_area_btn.setCheckable(True)
        self.expand_area_btn.setChecked(False)
        self.expand_area_btn.setToolTip(
            "Mở rộng vùng học tập: ẩn tiêu đề, bộ lọc và thanh tab phía trên (F11)"
        )
        self.expand_area_btn.clicked.connect(self.set_study_area_expanded)
        c_lay.addWidget(self.expand_area_btn)
        st_lay.addWidget(ctrl_card)

        # Study Canvas + Recall Right Bar
        split = QSplitter(Qt.Orientation.Horizontal)
        split.addWidget(self.canvas)

        recall_card = QFrame()
        self.recall_card = recall_card
        recall_card.setObjectName("SectionCard")
        recall_card.setMinimumWidth(290)
        recall_card.setMaximumWidth(370)
        rc_lay = QVBoxLayout(recall_card)
        rc_lay.setContentsMargins(14, 12, 14, 12)
        rc_lay.setSpacing(10)

        rc_title = QLabel("🧠 Tự Kiểm Tra Ghi Nhớ")
        rc_title.setObjectName("sectionTitle")
        rc_lay.addWidget(rc_title)

        self.cur_node_lbl = QLabel("Chọn một node trên sơ đồ để học.")
        self.cur_node_lbl.setWordWrap(True)
        self.cur_node_lbl.setStyleSheet("font-weight: 600;")
        rc_lay.addWidget(self.cur_node_lbl)

        self.cur_detail_lbl = QLabel("")
        self.cur_detail_lbl.setObjectName("mutedLabel")
        self.cur_detail_lbl.setWordWrap(True)
        rc_lay.addWidget(self.cur_detail_lbl)

        rev_row = QHBoxLayout()
        self.reveal_next_btn = AdaptivePushButton("👁 Lộ ý tiếp")
        self.reveal_next_btn.setObjectName("primaryBtn")
        self.reveal_next_btn.clicked.connect(self._reveal_next_node)
        self.reveal_all_btn = AdaptivePushButton("👁 Lộ tất cả")
        self.reveal_all_btn.clicked.connect(self._reveal_all_nodes)
        self.hide_all_btn = AdaptivePushButton("🙈 Ẩn lại")
        self.hide_all_btn.clicked.connect(self._hide_children_nodes)
        for b in (self.reveal_next_btn, self.reveal_all_btn, self.hide_all_btn):
            rev_row.addWidget(b)
        rc_lay.addLayout(rev_row)

        rc_lay.addWidget(QLabel("Tự đánh giá mức độ thuộc cho node đang chọn:"))
        self.rate_status_lbl = QLabel("Chưa đánh giá")
        self.rate_status_lbl.setObjectName("badgePill")
        rc_lay.addWidget(self.rate_status_lbl)

        r_grid = QHBoxLayout()
        b_fail = AdaptivePushButton("Chưa nhớ")
        b_fail.setObjectName("dangerBtn")
        b_fail.clicked.connect(lambda: self._rate_selected("not_remembered"))
        b_part = AdaptivePushButton("Nhớ một phần")
        b_part.setObjectName("warningBtn")
        b_part.clicked.connect(lambda: self._rate_selected("partial"))
        r_grid.addWidget(b_fail)
        r_grid.addWidget(b_part)
        rc_lay.addLayout(r_grid)

        r_grid2 = QHBoxLayout()
        b_ok = AdaptivePushButton("✅ Đã nhớ")
        b_ok.setObjectName("successBtn")
        b_ok.clicked.connect(lambda: self._rate_selected("remembered"))
        b_rev = AdaptivePushButton("🔁 Cần ôn lại")
        b_rev.clicked.connect(lambda: self._rate_selected("needs_review"))
        r_grid2.addWidget(b_ok)
        r_grid2.addWidget(b_rev)
        rc_lay.addLayout(r_grid2)

        self.ask_professor_btn = AdaptivePushButton(
            "🎓 Nhờ Giáo sư giải thích sâu\n(Hiểu bản chất, không học vẹt)"
        )
        self.ask_professor_btn.setObjectName("primaryBtn")
        self.ask_professor_btn.setToolTip(
            "Mở Phòng Giảng Giáo sư AI cho Mindmap/nhánh đang chọn để hiểu bản chất, "
            "cơ chế nhân quả và cách tự suy luận làm bài."
        )
        self.ask_professor_btn.clicked.connect(self._open_professor_for_selected)
        rc_lay.addWidget(self.ask_professor_btn)

        rc_lay.addStretch(1)
        split.addWidget(recall_card)
        split.setSizes([680, 320])
        st_lay.addWidget(split, 1)
        self.tabs.addTab(study_tab, "1. Học trên Mindmap")

        # --- Tab 2: 2-Stage Structure Recall & Branch Cloze Practice ---
        self.recall_practice = StructureRecallWidget(self._ctx, self)
        self.recall_practice.prev_requested.connect(lambda: self._step_mindmap(-1))
        self.recall_practice.next_requested.connect(lambda: self._step_mindmap(1))
        self.recall_practice.toggle_filter_requested.connect(self._on_toggle_filter_clicked)
        self.recall_practice.expand_area_requested.connect(self.set_study_area_expanded)
        self.recall_practice.state_changed.connect(self._schedule_save_state)
        self.tabs.addTab(self.recall_practice, "2. Luyện Dựng Nhánh && Điền Ý")

        # --- Tab 3: AI Professor Deep-Understanding Studio ---
        self.professor_explainer = ProfessorExplainerWidget(self._ctx, self)
        self.professor_explainer.prev_requested.connect(lambda: self._step_mindmap(-1))
        self.professor_explainer.next_requested.connect(lambda: self._step_mindmap(1))
        self.professor_explainer.toggle_filter_requested.connect(
            lambda: self._on_toggle_filter_clicked(not self.filter_bar.isVisible())
        )
        self.professor_explainer.toggle_expand_requested.connect(
            lambda: self.set_study_area_expanded(not self._area_expanded)
        )
        self.professor_explainer.toggle_star_requested.connect(self._toggle_current_star)
        self.professor_explainer.state_changed.connect(self._schedule_save_state)
        self.tabs.addTab(self.professor_explainer, "3. 🎓 Chuyên gia giải thích")

        # --- Tab 4: Notes & Bookmarks ---
        nb_tab = QWidget()
        nb_lay = QVBoxLayout(nb_tab)
        nb_lay.setContentsMargins(12, 12, 12, 12)
        nb_lay.setSpacing(10)

        nb_top = QHBoxLayout()
        self.nb_search = QLineEdit()
        self.nb_search.setPlaceholderText("Tìm kiếm ghi chú cá nhân và kiến thức đánh dấu...")
        self.nb_search.textChanged.connect(lambda _t: self._refresh_notes_bookmarks())
        self.nb_bm_only = QCheckBox("Chỉ hiện mục đã đánh dấu ★")
        self.nb_bm_only.toggled.connect(lambda _c: (self._refresh_notes_bookmarks(), self._schedule_save_state()))
        nb_top.addWidget(self.nb_search, 1)
        nb_top.addWidget(self.nb_bm_only)

        self.nb_toggle_filter_btn = QPushButton("🔎 Lọc")
        self.nb_toggle_filter_btn.setCheckable(True)
        self.nb_toggle_filter_btn.setChecked(True)
        self.nb_toggle_filter_btn.setToolTip("Hiện / ẩn thanh lọc Môn học, Chủ đề và Bộ đề cương")
        self.nb_toggle_filter_btn.clicked.connect(self._on_toggle_filter_clicked)
        nb_top.addWidget(self.nb_toggle_filter_btn)

        self.nb_expand_btn = QPushButton("⛶ Mở rộng")
        self.nb_expand_btn.setCheckable(True)
        self.nb_expand_btn.setChecked(False)
        self.nb_expand_btn.setToolTip("Mở rộng vùng học tập: ẩn tiêu đề, bộ lọc và thanh tab phía trên (F11)")
        self.nb_expand_btn.clicked.connect(self.set_study_area_expanded)
        nb_top.addWidget(self.nb_expand_btn)

        nb_lay.addLayout(nb_top)

        self._expand_shortcut = QShortcut(QKeySequence("F11"), self)
        self._expand_shortcut.setContext(Qt.ShortcutContext.WidgetWithChildrenShortcut)
        self._expand_shortcut.activated.connect(
            lambda: self.set_study_area_expanded(not self._area_expanded)
        )

        self.nb_list = QListWidget()
        self.nb_list.itemDoubleClicked.connect(self._open_nb_item)
        nb_lay.addWidget(self.nb_list, 1)
        self.tabs.addTab(nb_tab, "4. Ghi chú && Đánh dấu")

        self.scene.set_callbacks(
            {
                "select": self._on_study_node_clicked,
                "toggle_expand": self.controller.toggle_expand,
                "moved": lambda *_args: None,
                "focus_title_editor": lambda _nid: None,
                "add_child": lambda _nid: None,
                "add_sibling": lambda _nid: None,
                "expand_branch": self.controller.expand_branch,
                "collapse_branch": self.controller.collapse_branch,
                "duplicate": lambda _nid: None,
                "copy": lambda _nid: None,
                "paste": lambda _nid: None,
                "can_paste": lambda: False,
                "toggle_bookmark": lambda _nid: None,
                "convert_to_topic": lambda _nid: None,
                "delete": lambda _nid: None,
            }
        )
        self.controller.structure_changed.connect(self._rebuild_scene)
        self.controller.structure_changed.connect(self._schedule_save_state)
        self.controller.selection_changed.connect(self._on_selection_changed)
        self.controller.selection_changed.connect(self._schedule_save_state)

    def _schedule_save_state(self, *_args: object) -> None:
        if not self._restoring_state:
            self._save_state_timer.start()

    def _capture_mindmap_progress(self) -> dict[str, Any]:
        return {
            "study_mode": str(self.mode_combo.currentData() or "progressive"),
            "expanded_ids": sorted(self.controller.view_state.expanded_ids),
            "masked_ids": sorted(self._masked_ids),
            "selected_node_id": self.controller.view_state.selected_node_id,
            "selected_branch_id": self.branch_combo.currentData(),
            "recall": self.recall_practice.export_mindmap_progress(),
        }

    def _save_mindmap_progress_only(self, mindmap_id: str, *, persist: bool = True) -> None:
        if not mindmap_id:
            return
        raw_state = self._ctx.config.get("study_center_state", {})
        state: dict[str, Any] = copy.deepcopy(raw_state) if isinstance(raw_state, dict) else {}
        mindmaps = state.get("mindmaps")
        if not isinstance(mindmaps, dict):
            mindmaps = {}
        mindmaps.pop(mindmap_id, None)
        mindmaps[mindmap_id] = self._capture_mindmap_progress()
        while len(mindmaps) > 80:
            oldest = next(iter(mindmaps))
            mindmaps.pop(oldest, None)
        state["mindmaps"] = mindmaps
        self._ctx.config.set("study_center_state", state, persist=persist)

    def flush_study_state(self, *, persist: bool = True) -> None:
        if self._restoring_state or not self._ctx.workspace_id:
            return
        self._save_state_timer.stop()
        raw_state = self._ctx.config.get("study_center_state", {})
        state: dict[str, Any] = copy.deepcopy(raw_state) if isinstance(raw_state, dict) else {}
        workspaces = state.get("workspaces")
        if not isinstance(workspaces, dict):
            workspaces = {}
        mindmaps = state.get("mindmaps")
        if not isinstance(mindmaps, dict):
            mindmaps = {}

        cur_mid = self.mm_combo.currentData()
        workspaces[self._ctx.workspace_id] = {
            "active_tab": int(self.tabs.currentIndex()),
            "subject_id": self.filter_bar.subject_id,
            "topic_id": self.filter_bar.topic_id,
            "outline_set_id": self.filter_bar.outline_set_id,
            "starred_only": bool(self.filter_bar.starred_only),
            "selected_mindmap_id": str(cur_mid) if cur_mid else None,
            "study_mode": str(self.mode_combo.currentData() or "progressive"),
            "selected_branch_id": self.branch_combo.currentData(),
            "filter_visible": bool(self._filter_visible_pref),
            "recall_visible": bool(self._recall_visible_pref),
            "area_expanded": bool(self._area_expanded),
            "nb_bm_only": bool(self.nb_bm_only.isChecked()),
            "recall_prefs": self.recall_practice.export_practice_prefs(),
            "professor_prefs": self.professor_explainer.export_prefs(),
        }

        active_mid = self._current_loaded_mindmap_id or self.controller.mindmap_id
        if active_mid:
            mindmaps.pop(active_mid, None)
            mindmaps[active_mid] = self._capture_mindmap_progress()
            while len(mindmaps) > 80:
                oldest = next(iter(mindmaps))
                mindmaps.pop(oldest, None)

        state["workspaces"] = workspaces
        state["mindmaps"] = mindmaps
        self._ctx.config.set("study_center_state", state, persist=persist)

    def refresh_data(self) -> None:
        self.filter_bar.reload_options(self._ctx.workspace_id)
        if self._restored_workspace_id != self._ctx.workspace_id:
            self._restore_study_center_state()
        else:
            self._apply_filters()

    def _restore_study_center_state(self) -> None:
        raw_state = self._ctx.config.get("study_center_state", {})
        workspaces = raw_state.get("workspaces", {}) if isinstance(raw_state, dict) else {}
        ws_state = workspaces.get(self._ctx.workspace_id, {}) if isinstance(workspaces, dict) else {}
        self._restored_workspace_id = self._ctx.workspace_id
        if not isinstance(ws_state, dict) or not ws_state:
            self._apply_filters()
            return

        prev_restoring = self._restoring_state
        self._restoring_state = True
        try:
            self.filter_bar.set_filters(
                subject_id=ws_state.get("subject_id"),
                topic_id=ws_state.get("topic_id"),
                outline_set_id=ws_state.get("outline_set_id"),
                starred_only=bool(ws_state.get("starred_only", False)),
                emit_signal=False,
            )
            self._filter_visible_pref = bool(ws_state.get("filter_visible", True))
            self._recall_visible_pref = bool(ws_state.get("recall_visible", True))
            self.recall_card.setVisible(self._recall_visible_pref)
            self.toggle_recall_btn.blockSignals(True)
            self.toggle_recall_btn.setChecked(self._recall_visible_pref)
            self.toggle_recall_btn.blockSignals(False)

            self.nb_bm_only.blockSignals(True)
            self.nb_bm_only.setChecked(bool(ws_state.get("nb_bm_only", False)))
            self.nb_bm_only.blockSignals(False)

            saved_mode = str(ws_state.get("study_mode") or "")
            if saved_mode:
                m_idx = self.mode_combo.findData(saved_mode)
                if m_idx >= 0:
                    self.mode_combo.blockSignals(True)
                    self.mode_combo.setCurrentIndex(m_idx)
                    self.mode_combo.blockSignals(False)

            self.recall_practice.restore_practice_prefs(ws_state.get("recall_prefs") or {})
            self.professor_explainer.restore_prefs(ws_state.get("professor_prefs") or {})

            self._apply_filters(preferred_mindmap_id=ws_state.get("selected_mindmap_id"))

            saved_tab = int(ws_state.get("active_tab", 0) or 0)
            if 0 <= saved_tab < self.tabs.count():
                self.tabs.blockSignals(True)
                self.tabs.setCurrentIndex(saved_tab)
                self.tabs.blockSignals(False)

            area_exp = bool(ws_state.get("area_expanded", False))
            self.set_study_area_expanded(area_exp)
            if not area_exp:
                self._on_toggle_filter_clicked(self._filter_visible_pref)
            if saved_tab == 1:
                QTimer.singleShot(25, self.recall_practice.fit_active_canvas)
        finally:
            self._restoring_state = prev_restoring

    def _apply_filters(self, *, preferred_mindmap_id: str | None = None) -> None:
        items = self._ctx.mindmap_service.list_mindmaps(
            self._ctx.workspace_id,
            subject_id=self.filter_bar.subject_id,
            topic_id=self.filter_bar.topic_id,
            outline_set_id=self.filter_bar.outline_set_id,
            starred_only=self.filter_bar.starred_only,
        )
        self._filtered_items = items
        self.filter_bar.set_count_text(f"{len(items)} Mindmap")

        cur_id = preferred_mindmap_id if preferred_mindmap_id is not None else self.mm_combo.currentData()
        self.mm_combo.blockSignals(True)
        try:
            self.mm_combo.clear()
            if not items:
                self.mm_combo.addItem("— Không có Mindmap phù hợp —", None)
            else:
                for it in items:
                    prefix = "★ " if it.is_favorite else ""
                    self.mm_combo.addItem(f"{prefix}{it.title} ({it.node_count} nodes)", it.id)
                if cur_id:
                    idx = self.mm_combo.findData(cur_id)
                    if idx >= 0:
                        self.mm_combo.setCurrentIndex(idx)
        finally:
            self.mm_combo.blockSignals(False)

        selected_id = self.mm_combo.currentData()
        if not selected_id:
            self._current_loaded_mindmap_id = None
            self._masked_ids.clear()
            self._ratings.clear()
            self.branch_combo.blockSignals(True)
            try:
                self.branch_combo.clear()
                self.branch_combo.setVisible(False)
            finally:
                self.branch_combo.blockSignals(False)
            self.controller.clear_document()
            self.recall_practice.clear_mindmap()
            self.professor_explainer.load_mindmap(None)
            self.rate_status_lbl.setText("Chưa đánh giá")
            self.cur_node_lbl.setText("Không có Mindmap nào khớp bộ lọc đang chọn.")
            self.cur_detail_lbl.setText(
                "Hãy đổi Môn học / Chủ đề / Bộ đề cương hoặc bấm Xóa lọc."
            )
        else:
            cur_item = next((it for it in items if it.id == str(selected_id)), None)
            if (
                str(selected_id) != self.controller.mindmap_id
                or not self.controller.mindmap_id
                or (
                    cur_item is not None
                    and (
                        cur_item.title != self.controller.title
                        or cur_item.theme_id != self.controller.view_state.theme_id
                    )
                )
            ):
                self._load_selected_mindmap()

        self._sync_nav_and_star_buttons()
        self._refresh_notes_bookmarks()
        self._sync_filter_button_badge()
        self._schedule_save_state()

    def _sync_nav_and_star_buttons(self) -> None:
        mid = self.mm_combo.currentData()
        has_valid = bool(mid) and len(self._filtered_items) > 0
        idx = self.mm_combo.currentIndex() if has_valid else -1
        self.prev_mm_btn.setEnabled(has_valid and idx > 0)
        self.next_mm_btn.setEnabled(has_valid and idx < self.mm_combo.count() - 1)
        self.recall_practice.sync_nav_buttons(
            has_valid and idx > 0, has_valid and idx < self.mm_combo.count() - 1
        )
        cur_item = next((it for it in self._filtered_items if it.id == str(mid)), None)
        is_fav = bool(cur_item.is_favorite) if cur_item else False
        self.star_mm_btn.setEnabled(has_valid)
        self.star_mm_btn.blockSignals(True)
        try:
            self.star_mm_btn.setChecked(is_fav)
            self.star_mm_btn.setText("★" if is_fav else "☆")
        finally:
            self.star_mm_btn.blockSignals(False)
        pos_txt = f"Câu {idx + 1}/{len(self._filtered_items)}" if has_valid and idx >= 0 else ""
        self.professor_explainer.set_mindmap_context(
            cur_item.title if cur_item is not None else "Chưa chọn Mindmap",
            is_starred=is_fav,
            pos_text=pos_txt,
            total_count=len(self._filtered_items),
            can_prev=has_valid and idx > 0,
            can_next=has_valid and idx < self.mm_combo.count() - 1,
        )

    def _step_mindmap(self, delta: int) -> None:
        if not self._filtered_items:
            return
        nxt = self.mm_combo.currentIndex() + delta
        if 0 <= nxt < self.mm_combo.count() and self.mm_combo.itemData(nxt):
            self.mm_combo.setCurrentIndex(nxt)

    def _toggle_current_star(self) -> None:
        mid = self.mm_combo.currentData()
        if not mid:
            return
        self._ctx.mindmap_service.toggle_mindmap_favorite(str(mid))
        self._ctx.event_bus.mindmap_changed.emit(str(mid))
        self._apply_filters()

    def set_study_area_expanded(self, expanded: bool) -> None:
        """Expand or restore the study viewport by hiding header, filter bar, and tab bar."""
        self._area_expanded = bool(expanded)
        if self._area_expanded:
            self.header.setVisible(False)
            self.filter_bar.setVisible(False)
            self.tabs.tabBar().setVisible(False)
            self._outer_layout.setContentsMargins(6, 6, 6, 6)
            self._outer_layout.setSpacing(4)
            self._study_tab_layout.setContentsMargins(4, 4, 4, 4)
            self._study_tab_layout.setSpacing(6)
        else:
            self.header.setVisible(True)
            self.tabs.tabBar().setVisible(True)
            self.filter_bar.setVisible(self._filter_visible_pref)
            self._outer_layout.setContentsMargins(16, 12, 16, 12)
            self._outer_layout.setSpacing(10)
            self._study_tab_layout.setContentsMargins(10, 10, 10, 10)
            self._study_tab_layout.setSpacing(8)

        exp_text = "🗗 Thu gọn" if self._area_expanded else "⛶ Mở rộng"
        for btn in (self.expand_area_btn, self.nb_expand_btn, self.recall_practice.expand_area_btn):
            btn.blockSignals(True)
            btn.setChecked(self._area_expanded)
            btn.setText(exp_text)
            btn.blockSignals(False)

        filter_checked = False if self._area_expanded else self._filter_visible_pref
        for btn in (
            self.toggle_filter_btn,
            self.nb_toggle_filter_btn,
            self.recall_practice.toggle_filter_btn,
        ):
            btn.blockSignals(True)
            btn.setChecked(filter_checked)
            btn.blockSignals(False)

        self._sync_filter_button_badge()
        self.recall_practice.set_expanded_mode(self._area_expanded)
        self.professor_explainer.set_expanded_mode(self._area_expanded)
        self.professor_explainer.set_filter_panel_visible(filter_checked)
        if self.controller.mindmap_id:
            QTimer.singleShot(25, self.canvas.fit_to_screen)
        self._schedule_save_state()

    def _on_toggle_filter_clicked(self, checked: bool) -> None:
        if self._area_expanded and checked:
            self._filter_visible_pref = True
            self.filter_bar.setVisible(True)
        else:
            self._filter_visible_pref = bool(checked)
            self.filter_bar.setVisible(bool(checked))
        for btn in (
            self.toggle_filter_btn,
            self.nb_toggle_filter_btn,
            self.recall_practice.toggle_filter_btn,
        ):
            btn.blockSignals(True)
            btn.setChecked(bool(checked))
            btn.blockSignals(False)
        self._sync_filter_button_badge()
        self.professor_explainer.set_filter_panel_visible(bool(checked))
        self._schedule_save_state()

    def _on_toggle_recall_clicked(self, checked: bool) -> None:
        self._recall_visible_pref = bool(checked)
        self.recall_card.setVisible(bool(checked))
        if self.controller.mindmap_id:
            QTimer.singleShot(25, self.canvas.fit_to_screen)
        self._schedule_save_state()

    def _sync_filter_button_badge(self) -> None:
        label = (
            "🔎 Lọc ●"
            if self.filter_bar.has_active_filter and not self.filter_bar.isVisible()
            else "🔎 Lọc"
        )
        self.toggle_filter_btn.setText(label)
        self.nb_toggle_filter_btn.setText(label)
        self.recall_practice.toggle_filter_btn.setText(label)

    def _on_tab_changed(self, idx: int) -> None:
        if idx == 0 and self.controller.mindmap_id:
            QTimer.singleShot(25, self.canvas.fit_to_screen)
        elif idx == 1:
            QTimer.singleShot(25, self.recall_practice.fit_active_canvas)
        self._schedule_save_state()

    def refresh_theme(self) -> None:
        self.recall_practice.refresh_theme()
        self.professor_explainer.refresh_theme()

    def cleanup(self) -> None:
        self._save_state_timer.stop()
        if self._session_id is not None:
            self._study_timer.stop()
            try:
                self._ctx.study_mode_service.end_session(
                    self._session_id,
                    duration_seconds=self._elapsed_seconds,
                    nodes_reviewed=self._nodes_reviewed,
                )
            except Exception:
                pass
            self._session_id = None
        self.flush_study_state(persist=True)
        self.recall_practice.cleanup()
        self.professor_explainer.cleanup()

    def _restore_mindmap_specific_state(self, mindmap_id: str) -> None:
        raw_state = self._ctx.config.get("study_center_state", {})
        mindmaps = raw_state.get("mindmaps", {}) if isinstance(raw_state, dict) else {}
        saved_mm = mindmaps.get(mindmap_id) if isinstance(mindmaps, dict) else None
        if not isinstance(saved_mm, dict) or not saved_mm:
            return

        prev_restoring = self._restoring_state
        self._restoring_state = True
        try:
            cur_mode = str(self.mode_combo.currentData() or "progressive")
            if saved_mm.get("study_mode") == cur_mode:
                if cur_mode == "one_branch":
                    saved_bid = saved_mm.get("selected_branch_id")
                    if saved_bid:
                        b_idx = self.branch_combo.findData(saved_bid)
                        if b_idx >= 0:
                            self.branch_combo.blockSignals(True)
                            self.branch_combo.setCurrentIndex(b_idx)
                            self.branch_combo.blockSignals(False)
                            self._apply_one_branch()

                saved_exp = saved_mm.get("expanded_ids")
                if isinstance(saved_exp, list):
                    valid_exp = {str(nid) for nid in saved_exp if str(nid) in self.controller.nodes}
                    if valid_exp:
                        self.controller.view_state.expanded_ids = valid_exp

                if "masked_ids" in saved_mm and isinstance(saved_mm.get("masked_ids"), list):
                    self._masked_ids = {
                        str(nid)
                        for nid in saved_mm["masked_ids"]
                        if str(nid) in self.controller.nodes and str(nid) != self.controller.root_id
                    }

                sel_nid = saved_mm.get("selected_node_id")
                if sel_nid and str(sel_nid) in self.controller.nodes:
                    self.controller.view_state.selected_node_id = str(sel_nid)
                self._rebuild_scene()
                if self.controller.view_state.selected_node_id:
                    self._on_selection_changed(self.controller.view_state.selected_node_id)

            recall_saved = saved_mm.get("recall")
            if isinstance(recall_saved, dict):
                self.recall_practice.restore_mindmap_progress(recall_saved)
        finally:
            self._restoring_state = prev_restoring

    def _load_selected_mindmap(self) -> None:
        mid = self.mm_combo.currentData()
        if not mid:
            return
        new_mid = str(mid)
        prev_mid = self._current_loaded_mindmap_id
        if (
            not self._restoring_state
            and prev_mid
            and prev_mid != new_mid
            and self.controller.mindmap_id == prev_mid
        ):
            self._save_mindmap_progress_only(prev_mid, persist=True)

        agg = self._ctx.mindmap_service.load_mindmap(new_mid)
        self._current_loaded_mindmap_id = agg.mindmap_id
        self.controller.load_document(
            agg.mindmap_id,
            agg.title,
            agg.status,
            agg.root_node_id,
            agg.nodes,
            agg.view_state,
        )
        self._ratings = self._ctx.study_mode_service.get_mindmap_ratings(agg.mindmap_id)

        self.branch_combo.blockSignals(True)
        try:
            self.branch_combo.clear()
            for ch in self.controller.children_of(self.controller.root_id):
                self.branch_combo.addItem(ch.title, ch.id)
        finally:
            self.branch_combo.blockSignals(False)

        self.recall_practice.set_mindmap(agg)
        idx = self.mm_combo.currentIndex()
        cur_item = next((it for it in self._filtered_items if it.id == agg.mindmap_id), None)
        pos_txt = f"Câu {idx + 1}/{len(self._filtered_items)}" if idx >= 0 and self._filtered_items else ""
        self.professor_explainer.load_mindmap(
            agg,
            is_starred=bool(cur_item.is_favorite) if cur_item else False,
            pos_text=pos_txt,
            total_count=len(self._filtered_items),
        )
        self._sync_nav_and_star_buttons()
        self._apply_study_mode(user_triggered=False)
        self._restore_mindmap_specific_state(agg.mindmap_id)
        self._schedule_save_state()

    def _apply_study_mode(self, *, user_triggered: bool = True) -> None:
        if not self.controller.root_id:
            return
        mode = str(self.mode_combo.currentData())
        self.branch_combo.setVisible(mode == "one_branch")

        if mode in ("hide_reveal", "active_recall"):
            self._hide_children_nodes()
        elif mode == "one_branch":
            self._masked_ids.clear()
            self._apply_one_branch()
        elif mode == "one_level":
            self._masked_ids.clear()
            self.controller.expand_to_level(1)
            self._rebuild_scene()
        else:
            self._masked_ids.clear()
            self.controller.collapse_all()
            self.controller.expand_to_level(1)
            self._rebuild_scene()
        if mode == "focus" and user_triggered:
            self.set_study_area_expanded(True)
        QTimer.singleShot(25, self.canvas.fit_to_screen)
        if user_triggered:
            self._schedule_save_state()

    def _apply_one_branch(self) -> None:
        if not self.controller.root_id:
            return
        bid = self.branch_combo.currentData()
        self.controller.collapse_all()
        self.controller.view_state.expanded_ids.add(self.controller.root_id)
        if bid:
            self.controller.expand_branch(str(bid))
        self._rebuild_scene()
        self._schedule_save_state()

    def _hide_children_nodes(self) -> None:
        if self.controller.root_id:
            self.controller.collapse_all()
            self.controller.expand_to_level(1)
        self._masked_ids = {
            nid for nid in self.controller.nodes if nid != self.controller.root_id
        }
        self._rebuild_scene()
        if self.controller.mindmap_id:
            QTimer.singleShot(25, self.canvas.fit_to_screen)
        self._schedule_save_state()

    def _reveal_all_nodes(self) -> None:
        self._masked_ids.clear()
        self._rebuild_scene()
        self._schedule_save_state()

    def _reveal_next_node(self) -> None:
        ordered = sorted(
            self.controller.nodes.values(), key=lambda n: (n.depth, n.sort_order, n.title)
        )
        for nd in ordered:
            if nd.id in self._masked_ids:
                self._masked_ids.discard(nd.id)
                self.controller.reveal_node(nd.id)
                self._rebuild_scene()
                self.canvas.center_on_node(nd.id)
                self._schedule_save_state()
                return

    def _on_study_node_clicked(self, node_id: str) -> None:
        if node_id in self._masked_ids:
            self._masked_ids.discard(node_id)
            self._nodes_reviewed += 1
        self.controller.select_node(node_id)
        self._rebuild_scene()
        self._schedule_save_state()

    def _on_selection_changed(self, node_id: str) -> None:
        nd = self.controller.nodes.get(node_id)
        if nd is None:
            return
        if node_id in self._masked_ids:
            self.cur_node_lbl.setText("🔒 Đang ẩn — Hãy tự nhớ trước khi bấm Lộ ý!")
            self.cur_detail_lbl.setText("")
        else:
            self.cur_node_lbl.setText(nd.title)
            self.cur_detail_lbl.setText(
                "\n\n".join(x for x in (nd.summary, nd.detail) if x.strip())
                or "Node chưa có mô tả thêm."
            )
        rating = self._ratings.get(node_id)
        labels = {
            "not_remembered": "Chưa nhớ",
            "partial": "Nhớ một phần",
            "remembered": "✅ Đã nhớ",
            "needs_review": "🔁 Cần ôn lại",
        }
        self.rate_status_lbl.setText(labels.get(rating or "", "Chưa đánh giá"))

    def _rebuild_scene(self) -> None:
        self.scene.set_masked_nodes(self._masked_ids)

    def _rate_selected(self, rating: str) -> None:
        nid = self.controller.view_state.selected_node_id or self.controller.root_id
        if not self.controller.mindmap_id or not nid:
            return
        self._masked_ids.discard(nid)
        self._ctx.study_mode_service.rate_node(self.controller.mindmap_id, nid, rating)
        self._ratings[nid] = rating
        self._nodes_reviewed += 1
        self._on_selection_changed(nid)
        self._rebuild_scene()
        self._ctx.event_bus.questions_changed.emit("")

    def _open_professor_for_selected(self) -> None:
        if not self.controller.mindmap_id:
            QMessageBox.information(
                self,
                "Chưa chọn Mindmap",
                "Hãy chọn một Mindmap ở phía trên trước khi mở Giáo sư AI giải thích.",
            )
            return
        sel_id = self.controller.view_state.selected_node_id or self.controller.root_id
        self.professor_explainer.select_focus_node(sel_id)
        self.tabs.setCurrentIndex(2)

    def _toggle_session(self) -> None:
        if self._session_id is None:
            if not self.controller.mindmap_id:
                QMessageBox.information(self, "Chưa có Mindmap", "Hãy chọn một Mindmap để bắt đầu học.")
                return
            self._elapsed_seconds = 0
            self._nodes_reviewed = 0
            self._session_id = self._ctx.study_mode_service.start_session(
                self._ctx.workspace_id,
                self.controller.mindmap_id,
                mode=str(self.mode_combo.currentData()),
            )
            self._study_timer.start()
            self.session_btn.setText("⏹ Kết thúc")
            self.session_btn.setObjectName("dangerBtn")
            self.session_btn.style().unpolish(self.session_btn)
            self.session_btn.style().polish(self.session_btn)
        else:
            self._study_timer.stop()
            self._ctx.study_mode_service.end_session(
                self._session_id,
                duration_seconds=self._elapsed_seconds,
                nodes_reviewed=self._nodes_reviewed,
            )
            self._session_id = None
            self.session_btn.setText("▶ Bắt đầu")
            self.session_btn.setObjectName("primaryBtn")
            self.session_btn.style().unpolish(self.session_btn)
            self.session_btn.style().polish(self.session_btn)
            QMessageBox.information(
                self,
                "Hoàn thành phiên học",
                f"Đã lưu phiên học ({self._elapsed_seconds} giây • {self._nodes_reviewed} lượt ôn node).",
            )

    def _tick_timer(self) -> None:
        self._elapsed_seconds += 1
        mins, secs = divmod(self._elapsed_seconds, 60)
        self.timer_lbl.setText(f"⏱ {mins:02d}:{secs:02d}")

    def _refresh_notes_bookmarks(self) -> None:
        items = self._ctx.analytics_service.list_notes_and_bookmarks(
            self._ctx.workspace_id,
            query=self.nb_search.text(),
            bookmarked_only=self.nb_bm_only.isChecked(),
            subject_id=self.filter_bar.subject_id,
            topic_id=self.filter_bar.topic_id,
            outline_set_id=self.filter_bar.outline_set_id,
        )
        self.nb_list.setUpdatesEnabled(False)
        try:
            self.nb_list.clear()
            for it in items:
                star = "★ " if it.is_bookmarked else "📝 "
                kind = "Câu hỏi" if it.source_type == "question" else "Node Mindmap"
                row = QListWidgetItem(f"{star}[{kind}] {it.title}\n   {it.note_text[:180]}")
                row.setData(Qt.ItemDataRole.UserRole, it)
                self.nb_list.addItem(row)
        finally:
            self.nb_list.setUpdatesEnabled(True)

    def _open_nb_item(self, item: QListWidgetItem) -> None:
        it = item.data(Qt.ItemDataRole.UserRole)
        if it is None:
            return
        if it.source_type == "question":
            self._ctx.event_bus.open_outline_requested.emit(it.parent_id, it.entity_id)
        else:
            self._ctx.event_bus.open_mindmap_requested.emit(it.parent_id)
