"""Two-stage Active Recall Practice Widget: Branch Structure Builder + Cloze Fill + AI Review."""

from __future__ import annotations

import uuid

from PySide6.QtCore import Qt, QThreadPool, QTimer, Signal
from PySide6.QtWidgets import (
    QApplication,
    QButtonGroup,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPlainTextEdit,
    QProgressBar,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QSplitter,
    QStackedWidget,
    QTextBrowser,
    QVBoxLayout,
    QWidget,
)

from study_map_studio.ai_prompt.providers import AIProviderConfig, invoke_ai_provider
from study_map_studio.core.coordinator import BackgroundWorker
from study_map_studio.learning.structure_recall import (
    BranchFillSlot,
    FillCheckResult,
    StructureCheckResult,
    build_ai_review_prompt,
    build_fill_slots,
    depth_level_label,
    evaluate_fill_answers,
    evaluate_structure,
    extract_target_subtree,
    format_offline_report_markdown,
    render_feedback_html,
)
from study_map_studio.mindmap.canvas import MindmapCanvasView
from study_map_studio.mindmap.engine import MindmapDocumentController
from study_map_studio.mindmap.models import NodeData, ViewStateData
from study_map_studio.mindmap.scene import MindmapScene
from study_map_studio.services.mindmap_service import MindmapAggregate
from study_map_studio.ui.context import AppContext
from study_map_studio.ui.themes.app_theme import normalize_theme_name
from study_map_studio.ui.widgets.adaptive_button import AdaptivePushButton


def _safe_clear_layout(layout: QVBoxLayout) -> None:
    """Safely remove dynamic child widgets using hide() + deleteLater() (never setParent(None))."""
    while layout.count():
        item = layout.takeAt(0)
        w = item.widget()
        if w is not None:
            w.hide()
            w.deleteLater()
        elif item.layout() is not None:
            _safe_clear_layout(item.layout())  # type: ignore[arg-type]


class _PasteAIResponseDialog(QDialog):
    """Compact dialog allowing users to paste an external AI's grading/explanation."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Dán phản hồi chấm bài từ AI")
        self.resize(620, 420)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(14, 12, 14, 12)
        lay.setSpacing(8)
        lay.addWidget(
            QLabel(
                "Dán kết quả nhận xét / giải thích từ ChatGPT, Claude, Gemini hoặc DeepSeek vào đây:"
            )
        )
        self.editor = QPlainTextEdit()
        self.editor.setPlaceholderText("Dán nội dung Markdown phản hồi từ AI tại đây...")
        lay.addWidget(self.editor, 1)

        row = QHBoxLayout()
        paste_btn = QPushButton("📋 Dán từ Clipboard")
        paste_btn.clicked.connect(self._paste_cb)
        row.addWidget(paste_btn)
        row.addStretch(1)
        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        row.addWidget(buttons)
        lay.addLayout(row)

    def _paste_cb(self) -> None:
        cb = QApplication.clipboard()
        if cb is not None and cb.text().strip():
            self.editor.setPlainText(cb.text())


class StructureRecallWidget(QWidget):
    """Interactive 2-stage recall studio:
    Stage 1 — Remember & build Mindmap branch structure (check by depth 1/2/3/All).
    Stage 2 — Fill sentence-template branches, grade offline, and get AI review & explanations.
    """

    prev_requested = Signal()
    next_requested = Signal()
    toggle_filter_requested = Signal(bool)
    expand_area_requested = Signal(bool)

    def __init__(self, ctx: AppContext, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._ctx = ctx
        self.setObjectName("structureRecallWidget")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)

        self._agg: MindmapAggregate | None = None
        self._max_depth: int = 1  # 1 | 2 | 3 | 0 (All)
        self._stage_index: int = 0  # 0 = Structure Builder, 1 = Fill & AI Review
        self._s1_result: StructureCheckResult | None = None
        self._s2_slots: list[BranchFillSlot] = []
        self._s2_answers: dict[str, str] = {}
        self._s2_result: FillCheckResult | None = None
        self._s1_feedback_md: str = ""
        self._s2_feedback_md: str = ""
        self._slot_inputs: dict[str, QLineEdit] = {}
        self._slot_status_labels: dict[str, QLabel] = {}
        self._slot_hint_labels: dict[str, QLabel] = {}
        self._slot_cards: dict[str, QFrame] = {}
        self._syncing_s1_label = False
        self._ai_task_name = "structure_recall_ai_review"

        outer = QVBoxLayout(self)
        self._outer_layout = outer
        outer.setContentsMargins(10, 10, 10, 10)
        outer.setSpacing(8)

        # --- Top Control Bar ---
        top_card = QFrame()
        top_card.setObjectName("SubCard")
        t_lay = QHBoxLayout(top_card)
        t_lay.setContentsMargins(10, 8, 10, 8)
        t_lay.setSpacing(6)

        self.prev_btn = QPushButton("◀")
        self.prev_btn.setFixedWidth(32)
        self.prev_btn.setToolTip("Chuyển về câu / Mindmap trước")
        self.prev_btn.clicked.connect(self.prev_requested.emit)
        t_lay.addWidget(self.prev_btn)

        self.mm_title_lbl = QLabel("Chưa chọn Mindmap")
        self.mm_title_lbl.setStyleSheet("font-weight: 700;")
        self.mm_title_lbl.setMinimumWidth(80)
        self.mm_title_lbl.setSizePolicy(
            QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred
        )
        t_lay.addWidget(self.mm_title_lbl, 1)

        self.next_btn = QPushButton("▶")
        self.next_btn.setFixedWidth(32)
        self.next_btn.setToolTip("Chuyển sang câu / Mindmap tiếp theo")
        self.next_btn.clicked.connect(self.next_requested.emit)
        t_lay.addWidget(self.next_btn)

        t_lay.addWidget(QLabel("Cấp:"))
        self._depth_group = QButtonGroup(self)
        self._depth_group.setExclusive(True)
        self.depth_buttons: dict[int, QPushButton] = {}
        for d_val, d_lbl in ((1, "1"), (2, "2"), (3, "3"), (0, "All")):
            btn = QPushButton(d_lbl)
            btn.setProperty("compactIcon", True)
            btn.setFixedHeight(30)
            btn.setCheckable(True)
            btn.setChecked(d_val == self._max_depth)
            btn.setToolTip(f"Luyện tập theo phạm vi {depth_level_label(d_val)}")
            btn.clicked.connect(lambda _c, lv=d_val: self.set_depth_level(lv))
            self._depth_group.addButton(btn)
            self.depth_buttons[d_val] = btn
            t_lay.addWidget(btn)

        sep = QFrame()
        sep.setObjectName("ToolbarSep")
        sep.setFixedHeight(20)
        t_lay.addWidget(sep)

        self._stage_group = QButtonGroup(self)
        self._stage_group.setExclusive(True)
        self.stage1_btn = QPushButton("1. Dựng nhánh")
        self.stage1_btn.setCheckable(True)
        self.stage1_btn.setChecked(True)
        self.stage1_btn.setToolTip("Bước 1: Nhớ và dựng lại cấu trúc phân nhánh của câu hỏi")
        self.stage1_btn.clicked.connect(lambda _c=False: self.set_stage(0))
        self.stage2_btn = QPushButton("2. Điền mẫu câu")
        self.stage2_btn.setCheckable(True)
        self.stage2_btn.setToolTip("Bước 2: Điền từ vào mẫu câu các nhánh và kiểm tra cùng AI")
        self.stage2_btn.clicked.connect(lambda _c=False: self.set_stage(1))
        self._stage_group.addButton(self.stage1_btn)
        self._stage_group.addButton(self.stage2_btn)
        t_lay.addWidget(self.stage1_btn)
        t_lay.addWidget(self.stage2_btn)

        self.toggle_side_btn = QPushButton("◨ Bảng KQ")
        self.toggle_side_btn.setCheckable(True)
        self.toggle_side_btn.setChecked(True)
        self.toggle_side_btn.setToolTip("Hiện / ẩn bảng kiểm tra & giải thích bên phải")
        self.toggle_side_btn.clicked.connect(
            lambda checked: self.set_side_panel_visible(bool(checked))
        )
        t_lay.addWidget(self.toggle_side_btn)

        self.toggle_filter_btn = QPushButton("🔎 Lọc")
        self.toggle_filter_btn.setCheckable(True)
        self.toggle_filter_btn.setChecked(True)
        self.toggle_filter_btn.setToolTip("Hiện / ẩn thanh lọc Môn học, Chủ đề và Bộ đề cương")
        self.toggle_filter_btn.clicked.connect(
            lambda checked: self.toggle_filter_requested.emit(bool(checked))
        )
        t_lay.addWidget(self.toggle_filter_btn)

        self.expand_area_btn = QPushButton("⛶ Mở rộng")
        self.expand_area_btn.setCheckable(True)
        self.expand_area_btn.setChecked(False)
        self.expand_area_btn.setToolTip("Mở rộng vùng học tập: ẩn tiêu đề, bộ lọc và thanh tab phía trên (F11)")
        self.expand_area_btn.clicked.connect(
            lambda checked: self.expand_area_requested.emit(bool(checked))
        )
        t_lay.addWidget(self.expand_area_btn)
        outer.addWidget(top_card)

        # --- Stacked 2-Stage Workspace ---
        self.stage_stack = QStackedWidget()
        outer.addWidget(self.stage_stack, 1)

        self._build_stage1_ui()
        self._build_stage2_ui()
        self._render_empty_feedback()

    # ------------------------------------------------------------------
    # UI Construction
    # ------------------------------------------------------------------
    def _build_stage1_ui(self) -> None:
        page = QWidget()
        p_lay = QVBoxLayout(page)
        p_lay.setContentsMargins(0, 0, 0, 0)
        p_lay.setSpacing(6)

        # Compact Stage 1 Builder Toolbar
        bar = QFrame()
        bar.setObjectName("SubCard")
        b_lay = QHBoxLayout(bar)
        b_lay.setContentsMargins(8, 6, 8, 6)
        b_lay.setSpacing(5)

        self.s1_add_child_btn = QPushButton("➕")
        self.s1_add_child_btn.setProperty("compactIcon", True)
        self.s1_add_child_btn.setFixedHeight(30)
        self.s1_add_child_btn.setToolTip("Thêm nhánh con cho node đang chọn (Tab)")
        self.s1_add_child_btn.clicked.connect(lambda _c=False: self.add_structure_child())

        self.s1_add_sib_btn = QPushButton("↳")
        self.s1_add_sib_btn.setProperty("compactIcon", True)
        self.s1_add_sib_btn.setFixedHeight(30)
        self.s1_add_sib_btn.setToolTip("Thêm nhánh cùng cấp (Enter)")
        self.s1_add_sib_btn.clicked.connect(self.add_structure_sibling)

        self.s1_del_btn = QPushButton("🗑")
        self.s1_del_btn.setObjectName("dangerBtn")
        self.s1_del_btn.setProperty("compactIcon", True)
        self.s1_del_btn.setFixedHeight(30)
        self.s1_del_btn.setToolTip("Xóa nhánh đang chọn (Delete)")
        self.s1_del_btn.clicked.connect(self.delete_selected_structure_node)

        self.s1_reset_btn = QPushButton("↺")
        self.s1_reset_btn.setProperty("compactIcon", True)
        self.s1_reset_btn.setFixedHeight(30)
        self.s1_reset_btn.setToolTip("Xóa toàn bộ nhánh để dựng lại từ đầu")
        self.s1_reset_btn.clicked.connect(self.reset_stage1_skeleton)

        self.s1_fit_btn = QPushButton("⛶")
        self.s1_fit_btn.setProperty("compactIcon", True)
        self.s1_fit_btn.setFixedHeight(30)
        self.s1_fit_btn.setToolTip("Căn vừa màn hình (Ctrl+0)")
        self.s1_fit_btn.clicked.connect(lambda: self.s1_canvas.fit_to_screen())

        self.s1_zoom_out_btn = QPushButton("－")
        self.s1_zoom_out_btn.setProperty("compactIcon", True)
        self.s1_zoom_out_btn.setFixedHeight(30)
        self.s1_zoom_out_btn.setToolTip("Thu nhỏ sơ đồ (Ctrl+-)")

        self.s1_zoom_lbl = QLabel("100%")
        self.s1_zoom_lbl.setMinimumWidth(40)
        self.s1_zoom_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)

        self.s1_zoom_in_btn = QPushButton("＋")
        self.s1_zoom_in_btn.setProperty("compactIcon", True)
        self.s1_zoom_in_btn.setFixedHeight(30)
        self.s1_zoom_in_btn.setToolTip("Phóng to sơ đồ (Ctrl++)")

        self.s1_reset_zoom_btn = QPushButton("1:1")
        self.s1_reset_zoom_btn.setProperty("compactIcon", True)
        self.s1_reset_zoom_btn.setFixedHeight(30)
        self.s1_reset_zoom_btn.setToolTip("Đặt lại tỉ lệ 100%")

        self.s1_label_edit = QLineEdit()
        self.s1_label_edit.setPlaceholderText(
            "Tên gợi nhớ tùy chọn cho nhánh đang chọn (hoặc để nguyên Nhánh 1, 1.1...)"
        )
        self.s1_label_edit.textChanged.connect(self._on_s1_label_edited)

        self.s1_check_btn = QPushButton("✅ Kiểm tra cấu trúc")
        self.s1_check_btn.setObjectName("primaryBtn")
        self.s1_check_btn.setToolTip("So sánh khung nhánh bạn dựng với cấu trúc chuẩn của câu")
        self.s1_check_btn.clicked.connect(self.check_structure)

        self.s1_next_stage_btn = QPushButton("➡ Sang Bước 2")
        self.s1_next_stage_btn.setObjectName("successBtn")
        self.s1_next_stage_btn.setToolTip("Chuyển sang Bước 2: Điền từ vào mẫu câu các nhánh")
        self.s1_next_stage_btn.clicked.connect(lambda: self.set_stage(1))

        for w in (
            self.s1_add_child_btn,
            self.s1_add_sib_btn,
            self.s1_del_btn,
            self.s1_reset_btn,
            self.s1_fit_btn,
            self.s1_zoom_out_btn,
            self.s1_zoom_lbl,
            self.s1_zoom_in_btn,
            self.s1_reset_zoom_btn,
        ):
            b_lay.addWidget(w)
        b_lay.addWidget(self.s1_label_edit, 1)
        b_lay.addWidget(self.s1_check_btn)
        b_lay.addWidget(self.s1_next_stage_btn)
        p_lay.addWidget(bar)

        split = QSplitter(Qt.Orientation.Horizontal)

        # Stage 1 Visual Mindmap Skeleton Canvas (with inline '+' quick-add on every eligible card)
        self.s1_ctrl = MindmapDocumentController(self)
        self.s1_scene = MindmapScene(self.s1_ctrl, self)
        self.s1_scene.show_quick_add_button = True
        self.s1_scene.quick_add_max_depth = self._max_depth
        self.s1_canvas = MindmapCanvasView(self.s1_scene, self)
        self.s1_canvas.action_requested.connect(self._on_s1_canvas_shortcut)
        self.s1_canvas.zoom_changed.connect(
            lambda z: self.s1_zoom_lbl.setText(f"{int(round(z * 100))}%")
        )
        self.s1_zoom_out_btn.clicked.connect(self.s1_canvas.zoom_out)
        self.s1_zoom_in_btn.clicked.connect(self.s1_canvas.zoom_in)
        self.s1_reset_zoom_btn.clicked.connect(self.s1_canvas.reset_view)
        self.s1_scene.set_callbacks(
            {
                "select": self._on_s1_node_selected,
                "toggle_expand": self.s1_ctrl.toggle_expand,
                "moved": lambda *_a: None,
                "focus_title_editor": lambda _nid: self.s1_label_edit.setFocus(),
                "add_child": lambda nid: self.add_structure_child(parent_id=nid),
                "add_sibling": lambda nid: (self.s1_ctrl.select_node(nid), self.add_structure_sibling()),
                "expand_branch": self.s1_ctrl.expand_branch,
                "collapse_branch": self.s1_ctrl.collapse_branch,
                "duplicate": lambda _nid: None,
                "copy": lambda _nid: None,
                "paste": lambda _nid: None,
                "can_paste": lambda: False,
                "toggle_bookmark": lambda _nid: None,
                "convert_to_topic": lambda _nid: None,
                "delete": lambda nid: (
                    self.s1_ctrl.select_node(nid),
                    self.delete_selected_structure_node(),
                ),
            }
        )
        self.s1_ctrl.structure_changed.connect(self.s1_scene.rebuild)
        self.s1_ctrl.selection_changed.connect(self._on_s1_selection_changed)
        split.addWidget(self.s1_canvas)

        # Stage 1 Right Feedback & Hint Card
        right = QFrame()
        self.s1_right_card = right
        right.setObjectName("SectionCard")
        right.setMinimumWidth(290)
        right.setMaximumWidth(420)
        r_lay = QVBoxLayout(right)
        r_lay.setContentsMargins(14, 12, 14, 12)
        r_lay.setSpacing(8)

        r_title = QLabel("🌳 Bước 1: Nhớ Cấu Trúc Nhánh")
        r_title.setObjectName("sectionTitle")
        r_lay.addWidget(r_title)

        self.s1_status_pill = QLabel("Chưa kiểm tra")
        self.s1_status_pill.setObjectName("badgePill")
        r_lay.addWidget(self.s1_status_pill)

        hint_row = QHBoxLayout()
        self.s1_hint_btn = AdaptivePushButton("💡 Gợi ý số nhánh\n(Không lộ nội dung)")
        self.s1_hint_btn.setToolTip("Xem số lượng nhánh ở mỗi cấp mà không lộ đáp án")
        self.s1_hint_btn.clicked.connect(self._show_structure_hint)
        hint_row.addWidget(self.s1_hint_btn)
        r_lay.addLayout(hint_row)

        self.s1_feedback_view = QTextBrowser()
        self.s1_feedback_view.setOpenExternalLinks(True)
        r_lay.addWidget(self.s1_feedback_view, 1)

        split.addWidget(right)
        split.setSizes([660, 340])
        p_lay.addWidget(split, 1)
        self.stage_stack.addWidget(page)

    def _build_stage2_ui(self) -> None:
        page = QWidget()
        p_lay = QVBoxLayout(page)
        p_lay.setContentsMargins(0, 0, 0, 0)
        p_lay.setSpacing(6)

        main_split = QSplitter(Qt.Orientation.Horizontal)

        # Left column: Top = Live Mindmap Preview, Bottom = Sentence-Template Fill Cards
        left_split = QSplitter(Qt.Orientation.Vertical)

        # Stage 2 Live Preview Canvas
        self.s2_ctrl = MindmapDocumentController(self)
        self.s2_scene = MindmapScene(self.s2_ctrl, self)
        self.s2_canvas = MindmapCanvasView(self.s2_scene, self)
        self.s2_canvas.set_minimap_visible(False)
        self.s2_canvas.setMinimumHeight(190)
        self.s2_scene.set_callbacks(
            {
                "select": self._focus_fill_slot,
                "toggle_expand": self.s2_ctrl.toggle_expand,
                "moved": lambda *_a: None,
                "focus_title_editor": self._focus_fill_slot,
                "add_child": lambda _nid: None,
                "add_sibling": lambda _nid: None,
                "expand_branch": self.s2_ctrl.expand_branch,
                "collapse_branch": self.s2_ctrl.collapse_branch,
                "duplicate": lambda _nid: None,
                "copy": lambda _nid: None,
                "paste": lambda _nid: None,
                "can_paste": lambda: False,
                "toggle_bookmark": lambda _nid: None,
                "convert_to_topic": lambda _nid: None,
                "delete": lambda _nid: None,
            }
        )
        left_split.addWidget(self.s2_canvas)

        # Stage 2 Fill Form Card
        fill_card = QFrame()
        fill_card.setObjectName("SectionCard")
        f_lay = QVBoxLayout(fill_card)
        f_lay.setContentsMargins(12, 10, 12, 10)
        f_lay.setSpacing(8)

        f_top = QHBoxLayout()
        f_top.setSpacing(6)
        f_top.addWidget(QLabel("Kiểu điền:"))
        self.s2_mode_combo = QComboBox()
        self.s2_mode_combo.addItem("Mẫu câu gợi mở (Cloze)", "cloze")
        self.s2_mode_combo.addItem("Khung trống (Tự nhớ 100%)", "blank")
        self.s2_mode_combo.currentIndexChanged.connect(lambda _i: self._rebuild_stage2_slots())
        f_top.addWidget(self.s2_mode_combo, 1)

        self.s2_hint_all_btn = QPushButton("💡 Gợi ý từ khóa")
        self.s2_hint_all_btn.setToolTip("Hiện gợi ý từ khóa trọng tâm cho tất cả các nhánh")
        self.s2_hint_all_btn.clicked.connect(self._reveal_all_slot_hints)
        f_top.addWidget(self.s2_hint_all_btn)

        self.s2_clear_btn = QPushButton("↺ Xóa bài làm")
        self.s2_clear_btn.setToolTip("Xóa toàn bộ nội dung bạn đã điền để làm lại")
        self.s2_clear_btn.clicked.connect(self._clear_stage2_answers)
        f_top.addWidget(self.s2_clear_btn)

        self.s2_fit_btn = QPushButton("⛶")
        self.s2_fit_btn.setProperty("compactIcon", True)
        self.s2_fit_btn.setFixedHeight(30)
        self.s2_fit_btn.setToolTip("Căn sơ đồ Mindmap vừa màn hình (Ctrl+0)")
        self.s2_fit_btn.clicked.connect(lambda: self.s2_canvas.fit_to_screen())
        f_top.addWidget(self.s2_fit_btn)

        self.s2_zoom_out_btn = QPushButton("－")
        self.s2_zoom_out_btn.setProperty("compactIcon", True)
        self.s2_zoom_out_btn.setFixedHeight(30)
        self.s2_zoom_out_btn.setToolTip("Thu nhỏ sơ đồ (Ctrl+-)")
        self.s2_zoom_out_btn.clicked.connect(self.s2_canvas.zoom_out)
        f_top.addWidget(self.s2_zoom_out_btn)

        self.s2_zoom_lbl = QLabel("100%")
        self.s2_zoom_lbl.setMinimumWidth(40)
        self.s2_zoom_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        f_top.addWidget(self.s2_zoom_lbl)

        self.s2_zoom_in_btn = QPushButton("＋")
        self.s2_zoom_in_btn.setProperty("compactIcon", True)
        self.s2_zoom_in_btn.setFixedHeight(30)
        self.s2_zoom_in_btn.setToolTip("Phóng to sơ đồ (Ctrl++)")
        self.s2_zoom_in_btn.clicked.connect(self.s2_canvas.zoom_in)
        f_top.addWidget(self.s2_zoom_in_btn)

        self.s2_reset_zoom_btn = QPushButton("1:1")
        self.s2_reset_zoom_btn.setProperty("compactIcon", True)
        self.s2_reset_zoom_btn.setFixedHeight(30)
        self.s2_reset_zoom_btn.setToolTip("Đặt lại tỉ lệ 100%")
        self.s2_reset_zoom_btn.clicked.connect(self.s2_canvas.reset_view)
        f_top.addWidget(self.s2_reset_zoom_btn)

        self.s2_canvas.zoom_changed.connect(
            lambda z: self.s2_zoom_lbl.setText(f"{int(round(z * 100))}%")
        )
        f_lay.addLayout(f_top)

        self.s2_slots_scroll = QScrollArea()
        self.s2_slots_scroll.setWidgetResizable(True)
        self._s2_slots_container = QWidget()
        self._s2_slots_layout = QVBoxLayout(self._s2_slots_container)
        self._s2_slots_layout.setContentsMargins(0, 0, 6, 8)
        self._s2_slots_layout.setSpacing(8)
        self.s2_slots_scroll.setWidget(self._s2_slots_container)
        f_lay.addWidget(self.s2_slots_scroll, 1)

        left_split.addWidget(fill_card)
        left_split.setSizes([250, 390])
        main_split.addWidget(left_split)

        # Right column: Grading & AI Tutor Feedback
        ai_card = QFrame()
        self.s2_right_card = ai_card
        ai_card.setObjectName("SectionCard")
        ai_card.setMinimumWidth(320)
        ai_lay = QVBoxLayout(ai_card)
        ai_lay.setContentsMargins(14, 12, 14, 12)
        ai_lay.setSpacing(8)

        ai_title = QLabel("🧠 Bước 2: Chấm Bài & Giải Thích AI")
        ai_title.setObjectName("sectionTitle")
        ai_lay.addWidget(ai_title)

        self.s2_score_lbl = QLabel("Điền các nhánh bên trái rồi bấm Chấm bài hoặc Hỏi AI")
        self.s2_score_lbl.setObjectName("badgePill")
        self.s2_score_lbl.setWordWrap(True)
        ai_lay.addWidget(self.s2_score_lbl)

        btn_row1 = QHBoxLayout()
        btn_row1.setSpacing(6)
        self.s2_check_offline_btn = AdaptivePushButton("✅ Chấm Offline\n(Kiểm tra ngay)")
        self.s2_check_offline_btn.setObjectName("primaryBtn")
        self.s2_check_offline_btn.setToolTip(
            "Chấm nhanh offline theo từ khóa, chỉ ra ý còn thiếu và hiện đáp án gốc"
        )
        self.s2_check_offline_btn.clicked.connect(self.check_fill_offline)

        self.s2_ai_api_btn = AdaptivePushButton("🤖 Nhờ AI chấm\n(Gọi AI API)")
        self.s2_ai_api_btn.setObjectName("successBtn")
        self.s2_ai_api_btn.setToolTip(
            "Gửi bài làm lên AI API đã cấu hình trong Cài đặt để chấm theo bản chất, gợi ý điểm quan trọng & giải thích"
        )
        self.s2_ai_api_btn.clicked.connect(self.request_ai_api_review)
        btn_row1.addWidget(self.s2_check_offline_btn, 1)
        btn_row1.addWidget(self.s2_ai_api_btn, 1)
        ai_lay.addLayout(btn_row1)

        btn_row2 = QHBoxLayout()
        btn_row2.setSpacing(6)
        self.s2_copy_prompt_btn = AdaptivePushButton("📋 Copy Prompt AI\n(ChatGPT / Gemini)")
        self.s2_copy_prompt_btn.setToolTip(
            "Sao chép prompt đầy đủ bài làm & đáp án chuẩn để dán vào ChatGPT / Claude / Gemini / DeepSeek (không cần API key)"
        )
        self.s2_copy_prompt_btn.clicked.connect(self.copy_ai_review_prompt)

        self.s2_paste_ai_btn = AdaptivePushButton("📥 Dán phản hồi AI\n(Xem giải thích)")
        self.s2_paste_ai_btn.setToolTip(
            "Dán câu trả lời từ AI bên ngoài để đọc định dạng rõ ràng ngay trong ứng dụng"
        )
        self.s2_paste_ai_btn.clicked.connect(self._open_paste_ai_dialog)
        btn_row2.addWidget(self.s2_copy_prompt_btn, 1)
        btn_row2.addWidget(self.s2_paste_ai_btn, 1)
        ai_lay.addLayout(btn_row2)

        self.s2_ai_progress = QProgressBar()
        self.s2_ai_progress.setRange(0, 0)
        self.s2_ai_progress.setVisible(False)
        ai_lay.addWidget(self.s2_ai_progress)

        self.s2_feedback_view = QTextBrowser()
        self.s2_feedback_view.setOpenExternalLinks(True)
        ai_lay.addWidget(self.s2_feedback_view, 1)

        main_split.addWidget(ai_card)
        main_split.setSizes([610, 390])
        p_lay.addWidget(main_split, 1)
        self.stage_stack.addWidget(page)

    # ------------------------------------------------------------------
    # Public API & Synchronization
    # ------------------------------------------------------------------
    def set_mindmap(self, agg: MindmapAggregate) -> None:
        self._agg = agg
        self._s1_result = None
        self._s2_result = None
        self._s2_answers.clear()
        self.mm_title_lbl.setText(agg.title)
        self.mm_title_lbl.setToolTip(agg.title)
        self.reset_stage1_skeleton()
        self._rebuild_stage2_slots()

    def clear_mindmap(self) -> None:
        self._agg = None
        self._s1_result = None
        self._s2_result = None
        self._s2_slots = []
        self._s2_answers.clear()
        self.mm_title_lbl.setText("Không có Mindmap phù hợp")
        self.s1_ctrl.clear_document()
        self.s2_ctrl.clear_document()
        self._clear_slot_widgets()
        self._render_empty_feedback()

    def sync_nav_buttons(self, can_prev: bool, can_next: bool) -> None:
        self.prev_btn.setEnabled(can_prev)
        self.next_btn.setEnabled(can_next)

    def set_depth_level(self, max_depth: int) -> None:
        self._max_depth = int(max_depth)
        self.s1_scene.quick_add_max_depth = self._max_depth
        for d_val, btn in self.depth_buttons.items():
            btn.blockSignals(True)
            btn.setChecked(d_val == self._max_depth)
            btn.blockSignals(False)
        self._s1_result = None
        self._s2_result = None
        if self._agg is not None:
            self.reset_stage1_skeleton()
            self._rebuild_stage2_slots()

    def set_stage(self, stage_idx: int) -> None:
        self._stage_index = 1 if stage_idx == 1 else 0
        self.stage_stack.setCurrentIndex(self._stage_index)
        self.stage1_btn.blockSignals(True)
        self.stage2_btn.blockSignals(True)
        self.stage1_btn.setChecked(self._stage_index == 0)
        self.stage2_btn.setChecked(self._stage_index == 1)
        self.stage1_btn.blockSignals(False)
        self.stage2_btn.blockSignals(False)
        if self._agg is not None:
            if self._stage_index == 0:
                QTimer.singleShot(25, self.s1_canvas.fit_to_screen)
            else:
                QTimer.singleShot(25, self.s2_canvas.fit_to_screen)

    def showEvent(self, event) -> None:
        super().showEvent(event)
        if self._agg is not None:
            QTimer.singleShot(25, self.fit_active_canvas)

    def set_expanded_mode(self, expanded: bool) -> None:
        if expanded:
            self._outer_layout.setContentsMargins(4, 4, 4, 4)
            self._outer_layout.setSpacing(4)
        else:
            self._outer_layout.setContentsMargins(10, 10, 10, 10)
            self._outer_layout.setSpacing(8)
        QTimer.singleShot(25, self.fit_active_canvas)

    def set_side_panel_visible(self, visible: bool) -> None:
        show = bool(visible)
        self.s1_right_card.setVisible(show)
        self.s2_right_card.setVisible(show)
        self.toggle_side_btn.blockSignals(True)
        self.toggle_side_btn.setChecked(show)
        self.toggle_side_btn.blockSignals(False)
        QTimer.singleShot(25, self.fit_active_canvas)

    def fit_active_canvas(self) -> None:
        if self._agg is None:
            return
        if self._stage_index == 0:
            self.s1_canvas.fit_to_screen()
        else:
            self.s2_canvas.fit_to_screen()

    def refresh_theme(self) -> None:
        is_dark = normalize_theme_name(self._ctx.config.get("theme", "light")) == "dark"
        self.s1_feedback_view.setHtml(render_feedback_html(self._s1_feedback_md, is_dark=is_dark))
        self.s2_feedback_view.setHtml(render_feedback_html(self._s2_feedback_md, is_dark=is_dark))

    def cleanup(self) -> None:
        self._ctx.coordinator.release_task(self._ai_task_name)

    def _is_dark(self) -> bool:
        return normalize_theme_name(self._ctx.config.get("theme", "light")) == "dark"

    def _set_s1_feedback(self, md: str) -> None:
        self._s1_feedback_md = md
        self.s1_feedback_view.setHtml(render_feedback_html(md, is_dark=self._is_dark()))

    def _set_s2_feedback(self, md: str) -> None:
        self._s2_feedback_md = md
        self.s2_feedback_view.setHtml(render_feedback_html(md, is_dark=self._is_dark()))

    def _render_empty_feedback(self) -> None:
        self.s1_status_pill.setText("Chưa có Mindmap")
        self.s2_score_lbl.setText("Chưa có Mindmap")
        msg = "Hãy chọn một Mindmap ở bộ lọc phía trên để bắt đầu luyện dựng cấu trúc & điền ý."
        self._set_s1_feedback(msg)
        self._set_s2_feedback(msg)

    # ------------------------------------------------------------------
    # Stage 1: Interactive Branch Structure Builder
    # ------------------------------------------------------------------
    def reset_stage1_skeleton(self) -> None:
        if self._agg is None:
            return
        root_src = self._agg.nodes.get(self._agg.root_node_id)
        root_title = root_src.title if root_src else self._agg.title
        root_id = "user_root"
        nodes = {
            root_id: NodeData(
                id=root_id,
                parent_id=None,
                title=root_title,
                summary=f"Phạm vi luyện tập: {depth_level_label(self._max_depth)}",
                sort_order=0,
                depth=0,
                node_type="root",
                icon="🎯",
            )
        }
        vs = ViewStateData(
            expanded_ids={root_id},
            selected_node_id=root_id,
            theme_id=self._agg.view_state.theme_id,
            connector_style=self._agg.view_state.connector_style,
        )
        self.s1_ctrl.load_document(
            mindmap_id=f"practice_{self._agg.mindmap_id}",
            title=root_title,
            status="draft",
            root_id=root_id,
            nodes=nodes,
            view_state=vs,
        )
        self._s1_result = None
        self.s1_status_pill.setText(f"Mục tiêu: {depth_level_label(self._max_depth)}")
        self._set_s1_feedback(
            f"### 🎯 Hướng dẫn Bước 1 ({depth_level_label(self._max_depth)})\n"
            "1. Bấm thẳng nút **`+`** màu xanh ngay trên cạnh phải của **Root** hoặc bất kỳ nhánh nào để thêm nhánh con nhanh (hoặc dùng phím `Tab` / `Enter`).\n"
            "2. Chọn một nhánh và gõ tên gợi nhớ tùy chọn ở ô phía trên (hoặc giữ nguyên `Nhánh 1`, `Nhánh 1.1`...).\n"
            "3. Bấm **`✅ Kiểm tra cấu trúc`** để xem bạn đã nhớ đúng số nhánh và cách phân cấp chưa."
        )
        self._sync_s1_label_from_selection()
        QTimer.singleShot(25, self.s1_canvas.fit_to_screen)

    def _next_branch_name(self, parent_id: str) -> str:
        children = self.s1_ctrl.children_of(parent_id)
        next_idx = len(children) + 1
        parent = self.s1_ctrl.nodes.get(parent_id)
        if parent is None or parent_id == self.s1_ctrl.root_id:
            return f"Nhánh {next_idx}"
        # Build nested number if parent starts with "Nhánh X"
        p_title = parent.title.strip()
        if p_title.startswith("Nhánh "):
            return f"{p_title}.{next_idx}"
        return f"Nhánh con {next_idx}"

    def add_structure_child(self, parent_id: str | None = None) -> str | None:
        if self._agg is None or not self.s1_ctrl.root_id:
            return None
        resolved_parent = parent_id or self.s1_ctrl.view_state.selected_node_id or self.s1_ctrl.root_id
        parent = self.s1_ctrl.nodes.get(resolved_parent)
        if parent is None:
            return None
        next_depth = parent.depth + 1
        if self._max_depth > 0 and next_depth > self._max_depth:
            self.s1_status_pill.setText(
                f"Đã tới giới hạn {depth_level_label(self._max_depth)} — đổi Cấp độ ở trên để thêm sâu hơn"
            )
            return None

        new_id = f"u_{uuid.uuid4().hex[:8]}"
        siblings = self.s1_ctrl.children_of(resolved_parent)
        nd = NodeData(
            id=new_id,
            parent_id=resolved_parent,
            title=self._next_branch_name(resolved_parent),
            sort_order=len(siblings),
            depth=next_depth,
            node_type="leaf",
        )
        self.s1_ctrl.nodes[new_id] = nd
        self.s1_ctrl.view_state.expanded_ids.add(resolved_parent)
        self.s1_ctrl.view_state.selected_node_id = new_id
        self.s1_ctrl.structure_changed.emit()
        self.s1_ctrl.selection_changed.emit(new_id)
        return new_id

    def add_structure_sibling(self) -> str | None:
        if self._agg is None or not self.s1_ctrl.root_id:
            return None
        cur_id = self.s1_ctrl.view_state.selected_node_id or self.s1_ctrl.root_id
        if cur_id == self.s1_ctrl.root_id:
            return self.add_structure_child()
        cur = self.s1_ctrl.nodes.get(cur_id)
        if cur is None or cur.parent_id is None:
            return None
        self.s1_ctrl.view_state.selected_node_id = cur.parent_id
        return self.add_structure_child()

    def delete_selected_structure_node(self) -> None:
        cur_id = self.s1_ctrl.view_state.selected_node_id
        if not cur_id or cur_id == self.s1_ctrl.root_id or cur_id not in self.s1_ctrl.nodes:
            return
        parent_id = self.s1_ctrl.nodes[cur_id].parent_id or self.s1_ctrl.root_id
        # Collect entire subtree to delete
        to_remove: set[str] = set()
        stack = [cur_id]
        while stack:
            nid = stack.pop()
            to_remove.add(nid)
            for cid, cnd in self.s1_ctrl.nodes.items():
                if cnd.parent_id == nid and cid not in to_remove:
                    stack.append(cid)
        for nid in to_remove:
            self.s1_ctrl.nodes.pop(nid, None)
            self.s1_ctrl.view_state.expanded_ids.discard(nid)
        self.s1_ctrl.view_state.selected_node_id = parent_id
        self.s1_ctrl.structure_changed.emit()
        self.s1_ctrl.selection_changed.emit(parent_id)

    def _on_s1_node_selected(self, node_id: str) -> None:
        self.s1_ctrl.select_node(node_id)

    def _on_s1_selection_changed(self, _node_id: str) -> None:
        self.s1_scene.rebuild()
        self._sync_s1_label_from_selection()

    def _sync_s1_label_from_selection(self) -> None:
        nid = self.s1_ctrl.view_state.selected_node_id
        is_editable = bool(nid and nid != self.s1_ctrl.root_id and nid in self.s1_ctrl.nodes)
        self._syncing_s1_label = True
        try:
            self.s1_label_edit.setEnabled(is_editable)
            if is_editable and nid is not None:
                self.s1_label_edit.setText(self.s1_ctrl.nodes[nid].title)
            else:
                self.s1_label_edit.setText("")
        finally:
            self._syncing_s1_label = False

    def _on_s1_label_edited(self, text: str) -> None:
        if self._syncing_s1_label:
            return
        nid = self.s1_ctrl.view_state.selected_node_id
        if not nid or nid == self.s1_ctrl.root_id or nid not in self.s1_ctrl.nodes:
            return
        cleaned = text.strip()
        if cleaned:
            self.s1_ctrl.nodes[nid].title = cleaned
            self.s1_scene.rebuild()

    def _on_s1_canvas_shortcut(self, action: str) -> None:
        if action == "add_child":
            self.add_structure_child()
        elif action == "add_sibling":
            self.add_structure_sibling()
        elif action == "delete_node":
            self.delete_selected_structure_node()

    def _show_structure_hint(self) -> None:
        if self._agg is None:
            return
        sub_nodes, sub_children = extract_target_subtree(
            self._agg.nodes, self._agg.root_node_id, self._max_depth
        )
        by_depth: dict[int, int] = {}

        def _count(nid: str, d: int) -> None:
            if d > 0:
                by_depth[d] = by_depth.get(d, 0) + 1
            for cid in sub_children.get(nid, []):
                _count(cid, d + 1)

        if self._agg.root_node_id in sub_nodes:
            _count(self._agg.root_node_id, 0)

        l1_ids = sub_children.get(self._agg.root_node_id, [])
        lines = [f"### 💡 Gợi ý khung cấu trúc ({depth_level_label(self._max_depth)})"]
        for d in sorted(by_depth):
            lines.append(f"- **Cấp {d}:** có tổng cộng **{by_depth[d]} nhánh**.")
        if l1_ids and (self._max_depth == 0 or self._max_depth >= 2):
            sub_counts = [len(sub_children.get(cid, [])) for cid in l1_ids]
            lines.append(
                f"- **Số ý nhỏ cấp 2 của từng nhánh chính:** `{' • '.join(str(x) for x in sub_counts)}`"
            )
        self._set_s1_feedback("\n".join(lines))

    def check_structure(self) -> StructureCheckResult | None:
        if self._agg is None or not self.s1_ctrl.root_id:
            return None
        res = evaluate_structure(
            self._agg.nodes,
            self._agg.root_node_id,
            self.s1_ctrl.nodes,
            self.s1_ctrl.root_id,
            max_depth=self._max_depth,
        )
        self._s1_result = res

        # Paint visual feedback icons onto Stage 1 canvas nodes
        icon_map = {"ok": "✅", "missing": "⚠️", "extra": "❌"}
        for uid, nd in self.s1_ctrl.nodes.items():
            if uid == self.s1_ctrl.root_id:
                nd.icon = "✅" if res.is_exact_match else "🎯"
            else:
                st = res.node_statuses.get(uid, "ok")
                nd.icon = icon_map.get(st, "")
        self.s1_scene.rebuild()

        if res.is_exact_match:
            self.s1_status_pill.setText(
                f"✅ Chính xác 100%! ({res.user_total_branches}/{res.expected_total_branches} nhánh)"
            )
        else:
            self.s1_status_pill.setText(
                f"Độ khớp: {res.accuracy_percent:.0f}% ({res.user_total_branches}/{res.expected_total_branches} nhánh)"
            )

        lines = [
            f"## {'🎉 Đúng hoàn toàn cấu trúc!' if res.is_exact_match else '📊 Kết quả kiểm tra cấu trúc'}",
            f"- **Phạm vi:** {depth_level_label(self._max_depth)}",
            f"- **Độ chính xác cấu trúc:** **{res.accuracy_percent:.0f}%** "
            f"(bạn dựng {res.user_total_branches} / {res.expected_total_branches} nhánh)",
            "",
            "### Thống kê theo từng cấp",
        ]
        for lv in res.level_summaries:
            mark = "✅" if lv.status == "ok" else ("⚠️ Thiếu" if lv.status == "missing" else "❌ Dư")
            lines.append(f"- **Cấp {lv.depth}:** {lv.user_count} / {lv.expected_count} nhánh ({mark})")

        if res.issues:
            lines.append("")
            lines.append("### 🔍 Điểm cần điều chỉnh")
            for iss in res.issues:
                lines.append(f"- {iss}")
        else:
            lines.append("")
            lines.append(
                "- Tuyệt vời! Bạn đã nhớ chính xác cấu trúc phân nhánh. Hãy bấm **➡ Sang Bước 2** để điền từ vào mẫu câu!"
            )

        if res.matched_branch_notes:
            lines.append("")
            lines.append("### ✨ Nhãn gợi nhớ khớp nội dung")
            for note in res.matched_branch_notes:
                lines.append(f"- {note}")

        self._set_s1_feedback("\n".join(lines))
        return res

    # ------------------------------------------------------------------
    # Stage 2: Cloze Sentence-Template Fill + Offline & AI Review
    # ------------------------------------------------------------------
    def _clear_slot_widgets(self) -> None:
        self._slot_inputs.clear()
        self._slot_status_labels.clear()
        self._slot_hint_labels.clear()
        self._slot_cards.clear()
        _safe_clear_layout(self._s2_slots_layout)

    def _rebuild_stage2_slots(self) -> None:
        self._clear_slot_widgets()
        if self._agg is None:
            return
        blank_mode = str(self.s2_mode_combo.currentData() or "cloze")
        self._s2_slots = build_fill_slots(
            self._agg.nodes,
            self._agg.root_node_id,
            max_depth=self._max_depth,
            blank_mode=blank_mode,
        )
        self._s2_result = None

        # Build live Stage 2 visual Mindmap preview
        self._sync_stage2_canvas()

        if not self._s2_slots:
            lbl = QLabel("Mindmap này chưa có nhánh con trong cấp độ đã chọn.")
            lbl.setObjectName("mutedLabel")
            self._s2_slots_layout.addWidget(lbl)
            self._s2_slots_layout.addStretch(1)
            self.s2_score_lbl.setText("Không có nhánh để điền")
            return

        for slot in self._s2_slots:
            card = QFrame()
            card.setObjectName("SubCard")
            c_lay = QVBoxLayout(card)
            indent_left = 10 + max(0, slot.depth - 1) * 18
            c_lay.setContentsMargins(indent_left, 8, 10, 8)
            c_lay.setSpacing(5)

            hdr = QHBoxLayout()
            hdr.setSpacing(6)
            path_lbl = QLabel(f"{slot.path_label}  •  Cấp {slot.depth}")
            path_lbl.setObjectName("badgePill")
            hdr.addWidget(path_lbl)

            if slot.depth > 1:
                parent_lbl = QLabel(f"↳ thuộc {slot.parent_title_hint}")
                parent_lbl.setObjectName("mutedLabel")
                hdr.addWidget(parent_lbl, 1)
            else:
                hdr.addStretch(1)

            st_lbl = QLabel("")
            st_lbl.setStyleSheet("font-weight: 700;")
            self._slot_status_labels[slot.node_id] = st_lbl
            hdr.addWidget(st_lbl)

            hint_btn = QPushButton("💡")
            hint_btn.setProperty("compactIcon", True)
            hint_btn.setFixedHeight(26)
            hint_btn.setToolTip("Xem gợi ý từ khóa cho nhánh này")
            hint_btn.clicked.connect(lambda _c, sid=slot.node_id: self._toggle_single_hint(sid))
            hdr.addWidget(hint_btn)
            c_lay.addLayout(hdr)

            tpl_lbl = QLabel(f"Mẫu câu: {slot.sentence_template}")
            tpl_lbl.setWordWrap(True)
            tpl_lbl.setStyleSheet("font-weight: 600;")
            c_lay.addWidget(tpl_lbl)

            hint_lbl = QLabel("")
            hint_lbl.setObjectName("mutedLabel")
            hint_lbl.setWordWrap(True)
            hint_lbl.setVisible(False)
            self._slot_hint_labels[slot.node_id] = hint_lbl
            c_lay.addWidget(hint_lbl)

            edit = QLineEdit()
            edit.setPlaceholderText("Điền từ còn thiếu hoặc nội dung chính của nhánh này...")
            if slot.node_id in self._s2_answers:
                edit.setText(self._s2_answers[slot.node_id])
            edit.textChanged.connect(lambda txt, sid=slot.node_id: self._on_slot_text_changed(sid, txt))
            self._slot_inputs[slot.node_id] = edit
            c_lay.addWidget(edit)

            self._slot_cards[slot.node_id] = card
            self._s2_slots_layout.addWidget(card)

        self._s2_slots_layout.addStretch(1)
        self.s2_score_lbl.setText(
            f"Sẵn sàng: {len(self._s2_slots)} nhánh ({depth_level_label(self._max_depth)})"
        )
        self._set_s2_feedback(
            f"### ✍️ Bước 2: Điền nội dung vào mẫu câu ({depth_level_label(self._max_depth)})\n"
            f"- Có **{len(self._s2_slots)} nhánh** cần hoàn thiện theo mẫu câu bên trái.\n"
            "- Khi bạn gõ, sơ đồ Mindmap xem trước phía trên sẽ tự điền trực tiếp theo bài làm.\n"
            "- Làm xong hãy bấm **`✅ Chấm Offline`** để kiểm tra từ khóa tức thì, hoặc bấm **`🤖 Nhờ AI chấm`** / **`📋 Copy Prompt AI`** để AI nhận xét, gợi ý điểm quan trọng và giải thích sâu."
        )

    def _sync_stage2_canvas(self, *, fit_view: bool = True) -> None:
        if self._agg is None:
            return
        sub_nodes, _ = extract_target_subtree(
            self._agg.nodes, self._agg.root_node_id, self._max_depth
        )
        slot_by_id = {s.node_id: s for s in self._s2_slots}
        eval_by_id = (
            {ev.node_id: ev for ev in self._s2_result.evaluations}
            if self._s2_result is not None
            else {}
        )

        preview_nodes: dict[str, NodeData] = {}
        for nid, nd in sub_nodes.items():
            if nid == self._agg.root_node_id:
                preview_nodes[nid] = NodeData(
                    id=nid,
                    parent_id=None,
                    title=nd.title,
                    summary=f"{depth_level_label(self._max_depth)} • {len(self._s2_slots)} nhánh cần điền",
                    sort_order=0,
                    depth=0,
                    node_type="root",
                    icon="🎯",
                )
            else:
                slot = slot_by_id.get(nid)
                ans = self._s2_answers.get(nid, "").strip()
                ev = eval_by_id.get(nid)
                icon = ""
                if ev is not None:
                    icon = "✅" if ev.status == "correct" else ("🟡" if ev.status == "partial" else "❌")
                title_disp = ans if ans else (slot.path_label if slot else "______")
                sum_disp = (
                    (slot.sentence_template[:90] if slot else "")
                    if not ans
                    else (f"Mẫu: {slot.sentence_template[:70]}" if slot else "")
                )
                preview_nodes[nid] = NodeData(
                    id=nid,
                    parent_id=nd.parent_id,
                    title=title_disp,
                    summary=sum_disp,
                    sort_order=nd.sort_order,
                    depth=nd.depth,
                    node_type=nd.node_type,
                    icon=icon,
                )

        vs = ViewStateData(
            expanded_ids=set(preview_nodes.keys()),
            selected_node_id=self._agg.root_node_id,
            theme_id=self._agg.view_state.theme_id,
            connector_style=self._agg.view_state.connector_style,
        )
        self.s2_ctrl.load_document(
            mindmap_id=f"fill_{self._agg.mindmap_id}",
            title=self._agg.title,
            status="draft",
            root_id=self._agg.root_node_id,
            nodes=preview_nodes,
            view_state=vs,
        )
        self.s2_scene.rebuild()
        if fit_view:
            QTimer.singleShot(25, self.s2_canvas.fit_to_screen)

    def _on_slot_text_changed(self, node_id: str, text: str) -> None:
        self._s2_answers[node_id] = text
        if node_id in self.s2_ctrl.nodes:
            slot = next((s for s in self._s2_slots if s.node_id == node_id), None)
            cleaned = text.strip()
            self.s2_ctrl.nodes[node_id].title = (
                cleaned if cleaned else (slot.path_label if slot else "______")
            )
            self.s2_scene.rebuild()

    def _focus_fill_slot(self, node_id: str) -> None:
        self.s2_ctrl.select_node(node_id)
        self.s2_scene.rebuild()
        edit = self._slot_inputs.get(node_id)
        card = self._slot_cards.get(node_id)
        if card is not None:
            self.s2_slots_scroll.ensureWidgetVisible(card)
        if edit is not None:
            edit.setFocus()

    def _toggle_single_hint(self, node_id: str) -> None:
        slot = next((s for s in self._s2_slots if s.node_id == node_id), None)
        lbl = self._slot_hint_labels.get(node_id)
        if slot is None or lbl is None:
            return
        if lbl.isVisible():
            lbl.setVisible(False)
            return
        terms = slot.keywords or slot.blank_terms or [slot.expected_title]
        lbl.setText(f"💡 Từ khóa gợi ý: {', '.join(terms[:6])}")
        lbl.setVisible(True)

    def _reveal_all_slot_hints(self) -> None:
        for slot in self._s2_slots:
            lbl = self._slot_hint_labels.get(slot.node_id)
            if lbl is not None:
                terms = slot.keywords or slot.blank_terms or [slot.expected_title]
                lbl.setText(f"💡 Từ khóa gợi ý: {', '.join(terms[:6])}")
                lbl.setVisible(True)

    def _clear_stage2_answers(self) -> None:
        self._s2_answers.clear()
        self._s2_result = None
        for edit in self._slot_inputs.values():
            edit.blockSignals(True)
            edit.clear()
            edit.blockSignals(False)
        for lbl in self._slot_status_labels.values():
            lbl.setText("")
        self._sync_stage2_canvas(fit_view=False)
        self.s2_score_lbl.setText(f"Đã xóa bài làm — {len(self._s2_slots)} nhánh sẵn sàng")

    def check_fill_offline(self) -> FillCheckResult | None:
        if self._agg is None or not self._s2_slots:
            return None
        res = evaluate_fill_answers(self._s2_slots, self._s2_answers)
        self._s2_result = res

        for ev in res.evaluations:
            st_lbl = self._slot_status_labels.get(ev.node_id)
            if st_lbl is not None:
                badge = (
                    f"✅ {ev.score_percent:.0f}%"
                    if ev.status == "correct"
                    else (
                        f"🟡 {ev.score_percent:.0f}%"
                        if ev.status == "partial"
                        else f"❌ {ev.score_percent:.0f}%"
                    )
                )
                st_lbl.setText(badge)

        self._sync_stage2_canvas(fit_view=False)
        self.s2_score_lbl.setText(
            f"Điểm Offline: {res.overall_score:.0f}%  •  ✅ {res.correct_count}  |  🟡 {res.partial_count}  |  ❌ {res.wrong_count}"
        )
        md = format_offline_report_markdown(self._agg.title, self._max_depth, res)
        self._set_s2_feedback(md)
        return res

    def build_current_ai_prompt(self) -> str:
        if self._agg is None or not self._s2_slots:
            return ""
        if self._s2_result is None:
            self._s2_result = evaluate_fill_answers(self._s2_slots, self._s2_answers)
        return build_ai_review_prompt(
            self._agg.title,
            self._max_depth,
            self._s2_slots,
            self._s2_answers,
            offline_result=self._s2_result,
            structure_result=self._s1_result,
        )

    def copy_ai_review_prompt(self) -> str:
        prompt = self.build_current_ai_prompt()
        if not prompt:
            return ""
        cb = QApplication.clipboard()
        if cb is not None:
            cb.setText(prompt)
        self.s2_score_lbl.setText("📋 Đã sao chép Prompt AI vào Clipboard!")
        return prompt

    def request_ai_api_review(self) -> None:
        if self._agg is None or not self._s2_slots:
            return
        cfg = AIProviderConfig(
            provider=str(self._ctx.config.get("ai_provider", "none")),
            api_key=str(self._ctx.config.get("ai_api_key", "")),
            base_url=str(self._ctx.config.get("ai_base_url", "")),
            model=str(self._ctx.config.get("ai_model", "")),
        )
        if not cfg.is_configured():
            self.copy_ai_review_prompt()
            QMessageBox.information(
                self,
                "Chưa cấu hình AI API",
                "Bạn chưa cấu hình AI API trong mục Cài đặt.\n\n"
                "Ứng dụng đã tự động SAO CHÉP Prompt chấm bài vào Clipboard — bạn có thể dán trực tiếp "
                "vào ChatGPT / Claude / Gemini / DeepSeek miễn phí, rồi bấm 'Dán phản hồi AI' để xem giải thích!",
            )
            return

        stop_evt = self._ctx.coordinator.try_acquire_task(self._ai_task_name)
        if stop_evt is None:
            return

        prompt_text = self.build_current_ai_prompt()
        self.s2_ai_progress.setVisible(True)
        self.s2_ai_api_btn.setEnabled(False)
        self.s2_score_lbl.setText("🤖 Đang nhờ AI chấm bài & viết giải thích...")

        def _task(_evt, _emit_prog):
            return invoke_ai_provider(cfg, prompt_text)

        worker = BackgroundWorker(_task, stop_event=stop_evt)
        worker.signals.finished.connect(self._on_ai_review_success)
        worker.signals.error.connect(self._on_ai_review_error)
        QThreadPool.globalInstance().start(worker)

    def _on_ai_review_success(self, response_text: str) -> None:
        self._ctx.coordinator.release_task(self._ai_task_name)
        self.s2_ai_progress.setVisible(False)
        self.s2_ai_api_btn.setEnabled(True)
        self.s2_score_lbl.setText("🤖 AI đã chấm bài & hoàn tất giải thích")
        self._set_s2_feedback(str(response_text))

    def _on_ai_review_error(self, err_msg: str) -> None:
        self._ctx.coordinator.release_task(self._ai_task_name)
        self.s2_ai_progress.setVisible(False)
        self.s2_ai_api_btn.setEnabled(True)
        self.s2_score_lbl.setText("⚠️ Không gọi được AI API — đã sẵn sàng Copy Prompt")
        QMessageBox.warning(
            self,
            "Lỗi gọi AI API",
            f"Không thể kết nối AI API:\n{err_msg}\n\nBạn vẫn có thể dùng nút 'Copy Prompt AI' miễn phí.",
        )

    def _open_paste_ai_dialog(self) -> None:
        dlg = _PasteAIResponseDialog(self)
        if dlg.exec() == QDialog.DialogCode.Accepted:
            txt = dlg.editor.toPlainText().strip()
            if txt:
                self.s2_score_lbl.setText("🤖 Phản hồi giải thích từ AI")
                self._set_s2_feedback(txt)
