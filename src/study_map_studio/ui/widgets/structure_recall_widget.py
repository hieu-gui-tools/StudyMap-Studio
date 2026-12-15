"""Two-stage Active Recall Practice Widget: Branch Structure Builder + Cloze Fill + AI Review."""

from __future__ import annotations

import random
import uuid
from typing import Any

from PySide6.QtCore import QEvent, QObject, QPoint, QRect, QSize, Qt, QThreadPool, QTimer, Signal
from PySide6.QtWidgets import (
    QAbstractItemView,
    QApplication,
    QButtonGroup,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLayout,
    QLayoutItem,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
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
from qfluentwidgets import isDarkTheme

from study_map_studio.ai_prompt.providers import AIProviderConfig, invoke_ai_provider
from study_map_studio.core.coordinator import BackgroundWorker
from study_map_studio.learning.structure_recall import (
    BranchFillSlot,
    FillCheckResult,
    StructureCheckResult,
    build_ai_review_prompt,
    build_ai_wordbank_prompt,
    build_fill_slots,
    depth_level_label,
    evaluate_fill_answers,
    evaluate_structure,
    extract_target_subtree,
    format_offline_report_markdown,
    parse_ai_wordbank_response,
    render_feedback_html,
    render_filled_sentence,
)
from study_map_studio.mindmap.canvas import MindmapCanvasView
from study_map_studio.mindmap.engine import MindmapDocumentController
from study_map_studio.mindmap.models import NodeData, ViewStateData
from study_map_studio.mindmap.scene import MindmapScene
from study_map_studio.services.mindmap_service import MindmapAggregate
from study_map_studio.ui.context import AppContext
from study_map_studio.ui.themes.app_theme import normalize_theme_name
from study_map_studio.ui.widgets.adaptive_button import AdaptivePushButton
from study_map_studio.utils.text import normalize_vi_search

_CLOZE_DEPTH_PALETTE_LIGHT: tuple[tuple[str, str, str, str, str], ...] = (
    ("#EFF6FF", "#BFDBFE", "#2563EB", "#DBEAFE", "#1D4ED8"),  # Cấp 1 - Blue
    ("#ECFDF5", "#A7F3D0", "#059669", "#D1FAE5", "#047857"),  # Cấp 2 - Emerald
    ("#FFFBEB", "#FDE68A", "#D97706", "#FEF3C7", "#B45309"),  # Cấp 3 - Amber
    ("#F5F3FF", "#DDD6FE", "#7C3AED", "#EDE9FE", "#6D28D9"),  # Cấp 4 - Violet
    ("#FFF1F2", "#FECDD3", "#E11D48", "#FFE4E6", "#BE123C"),  # Cấp 5+ - Rose
)

_CLOZE_DEPTH_PALETTE_DARK: tuple[tuple[str, str, str, str, str], ...] = (
    ("#172536", "#28415F", "#60A5FA", "#1E3A5F", "#93C5FD"),  # Cấp 1 - Blue
    ("#132A24", "#214B3F", "#34D399", "#164336", "#6EE7B7"),  # Cấp 2 - Emerald
    ("#2B2214", "#533F1D", "#FBBF24", "#473415", "#FDE68A"),  # Cấp 3 - Amber
    ("#231B36", "#423266", "#A78BFA", "#352657", "#DDD6FE"),  # Cấp 4 - Violet
    ("#2D1922", "#5A2A3E", "#FB7185", "#4C1D32", "#FECDD3"),  # Cấp 5+ - Rose
)


def _style_cloze_slot_card(
    card: QFrame, path_lbl: QLabel, depth: int, *, is_dark: bool
) -> None:
    """Apply soft depth-tinted background, left accent bar & pill badge matching Mindmap depth."""
    palette = _CLOZE_DEPTH_PALETTE_DARK if is_dark else _CLOZE_DEPTH_PALETTE_LIGHT
    bg, border, accent, badge_bg, badge_fg = palette[(max(1, depth) - 1) % len(palette)]
    indent_px = min(48, max(0, depth - 1) * 16)
    card.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
    card.setStyleSheet(
        f"QFrame#clozeSlotCard {{"
        f"  background-color: {bg};"
        f"  border: 1px solid {border};"
        f"  border-left: 4px solid {accent};"
        f"  border-radius: 8px;"
        f"  margin-left: {indent_px}px;"
        f"}}"
    )
    path_lbl.setStyleSheet(
        f"QLabel {{"
        f"  background-color: {badge_bg};"
        f"  color: {badge_fg};"
        f"  border: 1px solid {border};"
        f"  border-radius: 10px;"
        f"  padding: 2px 9px;"
        f"  font-weight: 700;"
        f"  font-size: 11.5px;"
        f"}}"
    )


def _safe_clear_layout(layout: QLayout) -> None:
    """Safely remove dynamic child widgets using hide() + deleteLater() (never setParent(None))."""
    while layout.count():
        item = layout.takeAt(0)
        w = item.widget()
        if w is not None:
            w.hide()
            w.deleteLater()
        elif item.layout() is not None:
            _safe_clear_layout(item.layout())


class FlowLayout(QLayout):
    """Lightweight wrapping horizontal flow layout for inline Cloze segments and word pills."""

    def __init__(
        self,
        parent: QWidget | None = None,
        *,
        margin: int = 0,
        h_spacing: int = 6,
        v_spacing: int = 6,
    ) -> None:
        super().__init__(parent)
        self._items: list[QLayoutItem] = []
        self._h_space = h_spacing
        self._v_space = v_spacing
        if margin >= 0:
            self.setContentsMargins(margin, margin, margin, margin)

    def __del__(self) -> None:
        while self.count():
            self.takeAt(0)

    def addItem(self, item: QLayoutItem) -> None:  # noqa: N802
        self._items.append(item)

    def count(self) -> int:
        return len(self._items)

    def itemAt(self, index: int) -> QLayoutItem | None:  # noqa: N802
        if 0 <= index < len(self._items):
            return self._items[index]
        return None

    def takeAt(self, index: int) -> QLayoutItem | None:  # noqa: N802
        if 0 <= index < len(self._items):
            return self._items.pop(index)
        return None

    def expandingDirections(self) -> Qt.Orientation:  # noqa: N802
        return Qt.Orientation(0)

    def hasHeightForWidth(self) -> bool:  # noqa: N802
        return True

    def heightForWidth(self, width: int) -> int:  # noqa: N802
        return self._do_layout(QRect(0, 0, max(60, width), 0), test_only=True)

    def setGeometry(self, rect: QRect) -> None:  # noqa: N802
        super().setGeometry(rect)
        self._do_layout(rect, test_only=False)

    def sizeHint(self) -> QSize:  # noqa: N802
        return self.minimumSize()

    def minimumSize(self) -> QSize:  # noqa: N802
        size = QSize()
        for item in self._items:
            w = item.widget()
            if w is not None and w.isHidden():
                continue
            size = size.expandedTo(item.minimumSize())
        m = self.contentsMargins()
        size += QSize(m.left() + m.right(), m.top() + m.bottom())
        return size

    def _do_layout(self, rect: QRect, *, test_only: bool) -> int:
        m = self.contentsMargins()
        effective = rect.adjusted(m.left(), m.top(), -m.right(), -m.bottom())
        x = effective.x()
        y = effective.y()
        max_right = effective.right()

        rows: list[list[tuple[QLayoutItem, int, QSize]]] = []
        current_row: list[tuple[QLayoutItem, int, QSize]] = []
        row_height = 0

        for item in self._items:
            w = item.widget()
            if w is not None and w.isHidden():
                continue
            hint = item.sizeHint()
            if current_row and x + hint.width() > max_right + 1:
                rows.append(current_row)
                current_row = []
                x = effective.x()
                y += row_height + self._v_space
                row_height = 0

            current_row.append((item, x, hint))
            x += hint.width() + self._h_space
            row_height = max(row_height, hint.height())

        if current_row:
            rows.append(current_row)

        if not test_only:
            cur_y = effective.y()
            for row in rows:
                max_h = max((hint.height() for _, _, hint in row), default=0)
                for item, item_x, hint in row:
                    # Center shorter labels against the tallest widget on the same row
                    y_off = cur_y + (max_h - hint.height()) // 2
                    item.setGeometry(QRect(QPoint(item_x, y_off), hint))
                cur_y += max_h + self._v_space

        if not rows:
            return m.top() + m.bottom()
        return (y + row_height - rect.y()) + m.bottom()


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


class _AIWordBankDialog(QDialog):
    """Offline-first dialog to copy an AI Word Bank prompt and paste/save generated terms."""

    def __init__(self, prompt_text: str, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle("🤖 Nhờ AI tạo Ngân hàng từ Cloze")
        self.resize(640, 480)
        self.clear_requested = False

        lay = QVBoxLayout(self)
        lay.setContentsMargins(14, 12, 14, 12)
        lay.setSpacing(8)

        lay.addWidget(QLabel("1. Sao chép Prompt dưới đây gửi cho ChatGPT / Claude / Gemini:"))
        self.prompt_view = QPlainTextEdit(prompt_text)
        self.prompt_view.setReadOnly(True)
        self.prompt_view.setMaximumHeight(145)
        lay.addWidget(self.prompt_view)

        cp_row = QHBoxLayout()
        cp_btn = QPushButton("📋 Copy Prompt")
        cp_btn.clicked.connect(self._copy_prompt)
        cp_row.addWidget(cp_btn)
        cp_row.addStretch(1)
        lay.addLayout(cp_row)

        lay.addWidget(QLabel("2. Dán kết quả JSON (hoặc danh sách từ) do AI trả về vào đây:"))
        self.editor = QPlainTextEdit()
        self.editor.setPlaceholderText('Ví dụ: {"word_bank": [...], "distractors": [...]}')
        lay.addWidget(self.editor, 1)

        row = QHBoxLayout()
        paste_btn = QPushButton("📋 Dán từ Clipboard")
        paste_btn.clicked.connect(self._paste_cb)
        row.addWidget(paste_btn)

        clear_btn = QPushButton("↺ Xóa từ AI (Chỉ tự động)")
        clear_btn.setToolTip("Xóa danh sách từ AI đã lưu và chỉ dùng từ trích xuất tự động từ Mindmap")
        clear_btn.clicked.connect(self._request_clear)
        row.addWidget(clear_btn)
        row.addStretch(1)

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        ok_btn = buttons.button(QDialogButtonBox.StandardButton.Ok)
        if ok_btn is not None:
            ok_btn.setText("✅ Áp dụng & Lưu")
        cancel_btn = buttons.button(QDialogButtonBox.StandardButton.Cancel)
        if cancel_btn is not None:
            cancel_btn.setText("Hủy")
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        row.addWidget(buttons)
        lay.addLayout(row)

    def _copy_prompt(self) -> None:
        cb = QApplication.clipboard()
        if cb is not None:
            cb.setText(self.prompt_view.toPlainText())

    def _paste_cb(self) -> None:
        cb = QApplication.clipboard()
        if cb is not None and cb.text().strip():
            self.editor.setPlainText(cb.text())

    def _request_clear(self) -> None:
        self.clear_requested = True
        self.accept()


class _ClozeSuggestionPopup(QListWidget):
    """Compact single-column suggestion popup anchored above the active Cloze blank."""

    MAX_VISIBLE_ITEMS = 5
    ROW_HEIGHT = 30

    term_selected = Signal(str)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        self.setVerticalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
        self.setUniformItemSizes(True)
        self.itemClicked.connect(self._on_item_clicked)
        self.apply_theme(False)

    def _on_item_clicked(self, item: QListWidgetItem) -> None:
        if not (item.flags() & Qt.ItemFlag.ItemIsEnabled):
            return
        term = str(item.data(Qt.ItemDataRole.UserRole) or "")
        if term:
            self.term_selected.emit(term)

    def apply_theme(self, is_dark: bool) -> None:
        if is_dark:
            bg, fg, border = "#1E2530", "#E6EDF5", "#3B4A60"
            sel_bg, sel_fg = "#2563EB", "#FFFFFF"
            hov_bg, disabled_fg = "#293445", "#6B788D"
        else:
            bg, fg, border = "#FFFFFF", "#1A2433", "#C5D2E2"
            sel_bg, sel_fg = "#0B6E8C", "#FFFFFF"
            hov_bg, disabled_fg = "#EBF4F8", "#94A3B8"
        self.setStyleSheet(
            f"QListWidget {{"
            f"  background-color: {bg}; color: {fg};"
            f"  border: 1.5px solid {border}; border-radius: 8px; padding: 3px;"
            f"}}"
            f"QListWidget::item {{ padding: 4px 10px; border-radius: 5px; }}"
            f"QListWidget::item:hover {{ background-color: {hov_bg}; }}"
            f"QListWidget::item:selected {{ background-color: {sel_bg}; color: {sel_fg}; }}"
            f"QListWidget::item:disabled {{ color: {disabled_fg}; }}"
        )

    def step_selection(self, delta: int) -> None:
        count = self.count()
        if count <= 0:
            return
        cur = self.currentRow()
        if cur < 0:
            cur = -1 if delta > 0 else count
        for step in range(1, count + 1):
            cand = (cur + delta * step) % count
            it = self.item(cand)
            if it is not None and (it.flags() & Qt.ItemFlag.ItemIsEnabled):
                self.setCurrentRow(cand)
                self.scrollToItem(it)
                return

    def show_for_edit(self, edit: QLineEdit, entries: list[tuple[str, str, int]]) -> None:
        self.clear()
        if not entries:
            self.hide()
            return

        first_enabled = -1
        for idx, (raw_word, label, remaining) in enumerate(entries):
            item = QListWidgetItem(label)
            item.setData(Qt.ItemDataRole.UserRole, raw_word)
            item.setSizeHint(QSize(0, self.ROW_HEIGHT))
            if remaining <= 0:
                item.setFlags(item.flags() & ~Qt.ItemFlag.ItemIsEnabled)
                item.setToolTip(f"Đã dùng đủ '{raw_word}'")
            else:
                if first_enabled < 0:
                    first_enabled = idx
                item.setToolTip(f"Bấm để điền '{raw_word}'")
            self.addItem(item)

        visible_rows = min(len(entries), self.MAX_VISIBLE_ITEMS)
        popup_h = visible_rows * self.ROW_HEIGHT + 8
        popup_w = min(360, max(edit.width(), 220))
        self.setFixedSize(popup_w, popup_h)

        host = self.parentWidget()
        if host is not None:
            local_tl = edit.mapTo(host, QPoint(0, 0))
            x = local_tl.x()
            y = local_tl.y() - popup_h - 4
            if y < 4:
                y = local_tl.y() + edit.height() + 4
            x = max(4, min(x, max(4, host.width() - popup_w - 4)))
            self.move(x, y)
        if first_enabled >= 0:
            self.setCurrentRow(first_enabled)
        self.show()
        self.raise_()


class StructureRecallWidget(QWidget):
    """Interactive 2-stage recall studio:
    Stage 1 — Remember & build Mindmap branch structure (check by depth 1/2/3/All).
    Stage 2 — Fill sentence-template branches, grade offline, and get AI review & explanations.
    """

    prev_requested = Signal()
    next_requested = Signal()
    toggle_filter_requested = Signal(bool)
    expand_area_requested = Signal(bool)
    state_changed = Signal()

    def __init__(self, ctx: AppContext, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._ctx = ctx
        self.setObjectName("structureRecallWidget")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)

        self._agg: MindmapAggregate | None = None
        self._max_depth: int = 1  # 1 | 2 | 3 | 0 (All)
        self._stage_index: int = 0  # 0 = Structure Builder, 1 = Fill & AI Review
        self._restoring_state: bool = False
        self._s1_result: StructureCheckResult | None = None
        self._s2_slots: list[BranchFillSlot] = []
        self._s2_answers: dict[str, str] = {}
        self._s2_blank_answers: dict[str, list[str]] = {}
        self._s2_result: FillCheckResult | None = None
        self._s1_feedback_md: str = ""
        self._s2_feedback_md: str = ""
        self._slot_inputs: dict[str, QLineEdit] = {}
        self._slot_blank_inputs: dict[str, list[QLineEdit]] = {}
        self._slot_status_labels: dict[str, QLabel] = {}
        self._slot_hint_labels: dict[str, QLabel] = {}
        self._slot_hint_levels: dict[str, int] = {}
        self._slot_cards: dict[str, QFrame] = {}
        self._slot_path_labels: dict[str, QLabel] = {}
        self._slot_depths: dict[str, int] = {}
        self._wordbank_terms: list[tuple[str, str]] = []
        self._wordbank_pills: list[tuple[str, str, QPushButton]] = []
        self._wordbank_total_counts: dict[str, int] = {}
        self._wordbank_norm_unique_key: dict[str, str] = {}
        self._wordbank_expanded: bool = False
        self._wb_auto_count: int = 0
        self._wb_ai_extra_count: int = 0
        self._active_blank_edit: QLineEdit | None = None
        self._suggestion_popup = _ClozeSuggestionPopup(self)
        self._suggestion_popup.term_selected.connect(self._on_suggestion_chosen)
        self._suggestion_popup.apply_theme(self._is_dark())
        self._suggestion_popup.hide()
        self._syncing_s1_label = False
        self._ai_task_name = "structure_recall_ai_review"
        self._ai_wb_task_name = "structure_recall_ai_wordbank"
        app_inst = QApplication.instance()
        self._focus_conn_connected = False
        if app_inst is not None:
            app_inst.focusChanged.connect(self._on_app_focus_changed)
            self._focus_conn_connected = True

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
        self.s1_reset_btn.clicked.connect(self._on_user_reset_stage1)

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
        f_lay.setSpacing(6)

        f_top = QHBoxLayout()
        f_top.setSpacing(6)
        f_top.addWidget(QLabel("Kiểu điền:"))
        self.s2_mode_combo = QComboBox()
        self.s2_mode_combo.addItem("Thông minh (Cụm từ & Số liệu)", "cloze_smart")
        self.s2_mode_combo.addItem("Dễ (Gợi chữ cái đầu)", "cloze_easy")
        self.s2_mode_combo.addItem("Khó (Ẩn toàn bộ tên nhánh)", "cloze_hard")
        self.s2_mode_combo.addItem("Khung trống (Tự nhớ 100%)", "blank")
        self.s2_mode_combo.currentIndexChanged.connect(self._on_stage2_mode_changed)
        f_top.addWidget(self.s2_mode_combo, 1)

        self.s2_wordbank_btn = QPushButton("🎲 Ngân hàng từ")
        self.s2_wordbank_btn.setCheckable(True)
        self.s2_wordbank_btn.setToolTip(
            "Hiện/ẩn danh sách xáo trộn các cụm từ & số liệu cần điền để bấm chọn nhanh"
        )
        self.s2_wordbank_btn.toggled.connect(self._toggle_wordbank)
        f_top.addWidget(self.s2_wordbank_btn)

        self.s2_hint_all_btn = QPushButton("💡 Gợi ý")
        self.s2_hint_all_btn.setToolTip(
            "Bấm liên tiếp để xem gợi ý 3 mức cho tất cả các nhánh (Chữ cái đầu → Mở rộng → Đáp án)"
        )
        self.s2_hint_all_btn.clicked.connect(self._reveal_all_slot_hints)
        f_top.addWidget(self.s2_hint_all_btn)

        self.s2_clear_btn = QPushButton("↺ Xóa")
        self.s2_clear_btn.setToolTip("Xóa toàn bộ nội dung bạn đã điền để làm lại")
        self.s2_clear_btn.clicked.connect(self._clear_stage2_answers)
        f_top.addWidget(self.s2_clear_btn)
        f_lay.addLayout(f_top)

        # Row 2: Mindmap Preview Zoom Bar
        f_zoom = QHBoxLayout()
        f_zoom.setSpacing(6)
        preview_lbl = QLabel("Sơ đồ xem trước trực tiếp • Nhấn Enter để chuyển ô tiếp theo")
        preview_lbl.setObjectName("mutedLabel")
        f_zoom.addWidget(preview_lbl, 1)

        self.s2_fit_btn = QPushButton("⛶")
        self.s2_fit_btn.setProperty("compactIcon", True)
        self.s2_fit_btn.setFixedHeight(28)
        self.s2_fit_btn.setToolTip("Căn sơ đồ Mindmap vừa màn hình (Ctrl+0)")
        self.s2_fit_btn.clicked.connect(lambda: self.s2_canvas.fit_to_screen())
        f_zoom.addWidget(self.s2_fit_btn)

        self.s2_zoom_out_btn = QPushButton("－")
        self.s2_zoom_out_btn.setProperty("compactIcon", True)
        self.s2_zoom_out_btn.setFixedHeight(28)
        self.s2_zoom_out_btn.setToolTip("Thu nhỏ sơ đồ (Ctrl+-)")
        self.s2_zoom_out_btn.clicked.connect(self.s2_canvas.zoom_out)
        f_zoom.addWidget(self.s2_zoom_out_btn)

        self.s2_zoom_lbl = QLabel("100%")
        self.s2_zoom_lbl.setMinimumWidth(40)
        self.s2_zoom_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        f_zoom.addWidget(self.s2_zoom_lbl)

        self.s2_zoom_in_btn = QPushButton("＋")
        self.s2_zoom_in_btn.setProperty("compactIcon", True)
        self.s2_zoom_in_btn.setFixedHeight(28)
        self.s2_zoom_in_btn.setToolTip("Phóng to sơ đồ (Ctrl++)")
        self.s2_zoom_in_btn.clicked.connect(self.s2_canvas.zoom_in)
        f_zoom.addWidget(self.s2_zoom_in_btn)

        self.s2_reset_zoom_btn = QPushButton("1:1")
        self.s2_reset_zoom_btn.setProperty("compactIcon", True)
        self.s2_reset_zoom_btn.setFixedHeight(28)
        self.s2_reset_zoom_btn.setToolTip("Đặt lại tỉ lệ 100%")
        self.s2_reset_zoom_btn.clicked.connect(self.s2_canvas.reset_view)
        f_zoom.addWidget(self.s2_reset_zoom_btn)

        self.s2_canvas.zoom_changed.connect(
            lambda z: self.s2_zoom_lbl.setText(f"{int(round(z * 100))}%")
        )
        f_lay.addLayout(f_zoom)

        # Collapsible Word Bank Card
        self.s2_wordbank_card = QFrame()
        self.s2_wordbank_card.setObjectName("SubCard")
        self.s2_wordbank_card.setFocusPolicy(Qt.FocusPolicy.ClickFocus)
        self.s2_wordbank_card.setVisible(False)
        self.s2_wordbank_card.setProperty("isWordBankArea", True)
        wb_lay = QVBoxLayout(self.s2_wordbank_card)
        wb_lay.setContentsMargins(10, 8, 10, 8)
        wb_lay.setSpacing(6)
        wb_hdr = QHBoxLayout()
        wb_hdr.setSpacing(6)
        self.s2_wb_title_lbl = QLabel(
            "🎲 Ngân hàng từ (Tự động) — bấm để mở rộng hoặc chọn 🤖 AI tạo từ:"
        )
        self.s2_wb_title_lbl.setObjectName("mutedLabel")
        self.s2_wb_title_lbl.setWordWrap(True)
        self.s2_wb_title_lbl.setProperty("isWordBankArea", True)
        wb_hdr.addWidget(self.s2_wb_title_lbl, 1)

        self.s2_wb_ai_btn = QPushButton("🤖 AI tạo từ")
        self.s2_wb_ai_btn.setFixedHeight(26)
        self.s2_wb_ai_btn.setToolTip(
            "Nhờ AI tạo thêm cụm từ khóa & từ gây nhiễu sát nghĩa chuyên ngành"
        )
        self.s2_wb_ai_btn.clicked.connect(self._request_ai_wordbank)
        wb_hdr.addWidget(self.s2_wb_ai_btn)

        self.s2_wb_expand_btn = QPushButton("⤢")
        self.s2_wb_expand_btn.setProperty("compactIcon", True)
        self.s2_wb_expand_btn.setFixedHeight(26)
        self.s2_wb_expand_btn.setToolTip("Mở rộng / thu gọn Ngân hàng từ")
        self.s2_wb_expand_btn.clicked.connect(
            lambda: self._set_wordbank_expanded(not self._wordbank_expanded)
        )
        wb_hdr.addWidget(self.s2_wb_expand_btn)

        self.s2_wb_shuffle_btn = QPushButton("🔀 Trộn")
        self.s2_wb_shuffle_btn.setFixedHeight(26)
        self.s2_wb_shuffle_btn.setToolTip("Xáo trộn lại thứ tự các cụm từ")
        self.s2_wb_shuffle_btn.clicked.connect(self._rebuild_wordbank_pills)
        wb_hdr.addWidget(self.s2_wb_shuffle_btn)
        wb_lay.addLayout(wb_hdr)

        self._s2_wordbank_scroll = QScrollArea()
        self._s2_wordbank_scroll.setWidgetResizable(True)
        self._s2_wordbank_scroll.setFrameShape(QFrame.Shape.NoFrame)
        self._s2_wordbank_scroll.setHorizontalScrollBarPolicy(
            Qt.ScrollBarPolicy.ScrollBarAlwaysOff
        )
        self._s2_wordbank_scroll.setVerticalScrollBarPolicy(
            Qt.ScrollBarPolicy.ScrollBarAsNeeded
        )
        self._s2_wordbank_scroll.setProperty("isWordBankArea", True)
        self._s2_wordbank_scroll.viewport().setProperty("isWordBankArea", True)

        self._s2_wordbank_host = QWidget()
        self._s2_wordbank_host.setFocusPolicy(Qt.FocusPolicy.ClickFocus)
        self._s2_wordbank_host.setProperty("isWordBankArea", True)
        self._s2_wordbank_layout = FlowLayout(self._s2_wordbank_host, h_spacing=6, v_spacing=6)
        self._s2_wordbank_scroll.setWidget(self._s2_wordbank_host)
        self._s2_wordbank_scroll.setFixedHeight(72)
        wb_lay.addWidget(self._s2_wordbank_scroll)

        for wb_w in (
            self.s2_wordbank_card,
            self.s2_wb_title_lbl,
            self._s2_wordbank_scroll,
            self._s2_wordbank_scroll.viewport(),
            self._s2_wordbank_host,
        ):
            wb_w.installEventFilter(self)

        self._s2_wb_empty_lbl = QLabel("")
        self._s2_wb_empty_lbl.setObjectName("mutedLabel")
        self._s2_wb_empty_lbl.setVisible(False)
        wb_lay.addWidget(self._s2_wb_empty_lbl)
        f_lay.addWidget(self.s2_wordbank_card)

        self.s2_slots_scroll = QScrollArea()
        self.s2_slots_scroll.setWidgetResizable(True)
        self.s2_slots_scroll.verticalScrollBar().valueChanged.connect(
            lambda _v: self._suggestion_popup.hide()
        )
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
        self._s2_blank_answers.clear()
        self._slot_hint_levels.clear()
        self._wordbank_expanded = False
        self._active_blank_edit = None
        self.mm_title_lbl.setText(agg.title)
        self.mm_title_lbl.setToolTip(agg.title)
        self.reset_stage1_skeleton()
        self._rebuild_stage2_slots()

    def clear_mindmap(self) -> None:
        self._suggestion_popup.hide()
        self._agg = None
        self._s1_result = None
        self._s2_result = None
        self._s2_slots = []
        self._s2_answers.clear()
        self._s2_blank_answers.clear()
        self._slot_hint_levels.clear()
        self._wordbank_expanded = False
        self._wb_auto_count = 0
        self._wb_ai_extra_count = 0
        self._active_blank_edit = None
        self.mm_title_lbl.setText("Không có Mindmap phù hợp")
        self.s1_ctrl.clear_document()
        self.s2_ctrl.clear_document()
        self._clear_slot_widgets()
        self._wordbank_terms.clear()
        self._wordbank_pills.clear()
        self._wordbank_total_counts.clear()
        self._wordbank_norm_unique_key.clear()
        _safe_clear_layout(self._s2_wordbank_layout)
        self._s2_wb_empty_lbl.setVisible(False)
        self.s2_wb_title_lbl.setText(
            "🎲 Ngân hàng từ (Tự động) — bấm để mở rộng hoặc chọn 🤖 AI tạo từ:"
        )
        self._render_empty_feedback()

    def sync_nav_buttons(self, can_prev: bool, can_next: bool) -> None:
        self.prev_btn.setEnabled(can_prev)
        self.next_btn.setEnabled(can_next)

    def _emit_state_changed(self) -> None:
        if not self._restoring_state:
            self.state_changed.emit()

    def export_practice_prefs(self) -> dict[str, Any]:
        return {
            "stage": int(self._stage_index),
            "max_depth": int(self._max_depth),
            "cloze_mode": str(self.s2_mode_combo.currentData() or "cloze_smart"),
            "wordbank_open": bool(self.s2_wordbank_btn.isChecked()),
            "side_panel_visible": bool(self.toggle_side_btn.isChecked()),
        }

    def restore_practice_prefs(self, prefs: dict[str, Any]) -> None:
        if not isinstance(prefs, dict) or not prefs:
            return
        self._restoring_state = True
        try:
            if "max_depth" in prefs:
                try:
                    d_val = int(prefs["max_depth"])
                    if d_val in (0, 1, 2, 3):
                        self.set_depth_level(d_val)
                except (TypeError, ValueError):
                    pass

            cloze_mode = str(prefs.get("cloze_mode") or "")
            if cloze_mode:
                c_idx = self.s2_mode_combo.findData(cloze_mode)
                if c_idx >= 0 and c_idx != self.s2_mode_combo.currentIndex():
                    self.s2_mode_combo.blockSignals(True)
                    self.s2_mode_combo.setCurrentIndex(c_idx)
                    self.s2_mode_combo.blockSignals(False)
                    if self._agg is not None:
                        self._rebuild_stage2_slots()

            if "stage" in prefs:
                try:
                    self.set_stage(int(prefs["stage"]))
                except (TypeError, ValueError):
                    pass

            if "side_panel_visible" in prefs:
                self.set_side_panel_visible(bool(prefs["side_panel_visible"]))

            if "wordbank_open" in prefs:
                want_wb = bool(prefs["wordbank_open"])
                self.s2_wordbank_btn.setChecked(want_wb)
                self._set_wordbank_expanded(False)
        finally:
            self._restoring_state = False

    def export_mindmap_progress(self) -> dict[str, Any]:
        if self._agg is None:
            return {}
        root_id = self.s1_ctrl.root_id or "user_root"
        s1_nodes: list[dict[str, Any]] = []
        for nd in sorted(
            self.s1_ctrl.nodes.values(), key=lambda x: (x.depth, x.sort_order, x.id)
        ):
            if nd.id == root_id or not nd.parent_id:
                continue
            s1_nodes.append(
                {
                    "id": nd.id,
                    "parent_id": nd.parent_id,
                    "title": nd.title,
                    "depth": int(nd.depth),
                    "sort_order": int(nd.sort_order),
                }
            )
        s2_blanks = {
            nid: list(vals)
            for nid, vals in self._s2_blank_answers.items()
            if any(v.strip() for v in vals)
        }
        return {
            "s1_depth": int(self._max_depth),
            "s1_nodes": s1_nodes,
            "s2_cloze_mode": str(self.s2_mode_combo.currentData() or "cloze_smart"),
            "s2_max_depth": int(self._max_depth),
            "s2_blank_answers": s2_blanks,
        }

    def restore_mindmap_progress(self, progress: dict[str, Any]) -> None:
        if self._agg is None or not isinstance(progress, dict) or not progress:
            return
        self._restoring_state = True
        try:
            # Restore Stage 1 branch skeleton if depth matches and saved branches exist
            s1_saved = progress.get("s1_nodes")
            if (
                progress.get("s1_depth") == self._max_depth
                and isinstance(s1_saved, list)
                and s1_saved
            ):
                root_id = self.s1_ctrl.root_id or "user_root"
                root_nd = self.s1_ctrl.nodes.get(root_id)
                if root_nd is not None:
                    nodes: dict[str, NodeData] = {root_id: root_nd}
                    expanded: set[str] = {root_id}
                    ordered = sorted(
                        (x for x in s1_saved if isinstance(x, dict)),
                        key=lambda x: (int(x.get("depth", 1)), int(x.get("sort_order", 0))),
                    )
                    for item in ordered:
                        nid = str(item.get("id") or "").strip()
                        pid = str(item.get("parent_id") or "").strip()
                        if not nid or nid == root_id or pid not in nodes:
                            continue
                        p_depth = nodes[pid].depth
                        d_val = p_depth + 1
                        if self._max_depth > 0 and d_val > self._max_depth:
                            continue
                        nodes[pid].node_type = "root" if pid == root_id else "branch"
                        expanded.add(pid)
                        nodes[nid] = NodeData(
                            id=nid,
                            parent_id=pid,
                            title=str(item.get("title") or "Nhánh"),
                            sort_order=int(item.get("sort_order", 0)),
                            depth=d_val,
                            node_type="leaf",
                        )
                    if len(nodes) > 1:
                        vs = ViewStateData(
                            expanded_ids=expanded,
                            selected_node_id=root_id,
                            theme_id=self._agg.view_state.theme_id,
                            connector_style=self._agg.view_state.connector_style,
                        )
                        self.s1_ctrl.load_document(
                            mindmap_id=f"practice_{self._agg.mindmap_id}",
                            title=root_nd.title,
                            status="draft",
                            root_id=root_id,
                            nodes=nodes,
                            view_state=vs,
                        )
                        self.s1_status_pill.setText(
                            f"Đã khôi phục {len(nodes) - 1} nhánh ({depth_level_label(self._max_depth)})"
                        )
                        self._sync_s1_label_from_selection()

            # Restore Stage 2 Cloze blank answers if mode matches
            cur_mode = str(self.s2_mode_combo.currentData() or "cloze_smart")
            saved_blanks = progress.get("s2_blank_answers")
            if (
                progress.get("s2_cloze_mode") == cur_mode
                and isinstance(saved_blanks, dict)
                and self._s2_slots
            ):
                restored_any = False
                for slot in self._s2_slots:
                    raw_arr = saved_blanks.get(slot.node_id)
                    if not isinstance(raw_arr, list):
                        continue
                    b_count = max(1, len(slot.cloze_blanks))
                    arr = [str(raw_arr[i]) if i < len(raw_arr) else "" for i in range(b_count)]
                    self._s2_blank_answers[slot.node_id] = arr
                    edits = self._slot_blank_inputs.get(slot.node_id, [])
                    for idx, ed in enumerate(edits):
                        if idx < len(arr):
                            ed.blockSignals(True)
                            ed.setText(arr[idx])
                            self._apply_blank_status_style(ed, "")
                            ed.blockSignals(False)
                    if any(v.strip() for v in arr):
                        self._s2_answers[slot.node_id] = render_filled_sentence(slot, arr)
                        restored_any = True
                if restored_any:
                    self._sync_stage2_canvas(fit_view=False)
                    if self._wordbank_pills:
                        self._refresh_wordbank_counts(update_layout=self.s2_wordbank_card.isVisible())
        finally:
            self._restoring_state = False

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
        self._emit_state_changed()

    def set_stage(self, stage_idx: int) -> None:
        self._stage_index = 1 if stage_idx == 1 else 0
        self.stage_stack.setCurrentIndex(self._stage_index)
        self.stage1_btn.blockSignals(True)
        self.stage2_btn.blockSignals(True)
        self.stage1_btn.setChecked(self._stage_index == 0)
        self.stage2_btn.setChecked(self._stage_index == 1)
        self.stage1_btn.blockSignals(False)
        self.stage2_btn.blockSignals(False)
        if self._stage_index != 1:
            self._suggestion_popup.hide()
        if self._agg is not None:
            if self._stage_index == 0:
                QTimer.singleShot(25, self.s1_canvas.fit_to_screen)
            else:
                QTimer.singleShot(25, self.s2_canvas.fit_to_screen)
        self._emit_state_changed()

    def showEvent(self, event) -> None:
        super().showEvent(event)
        if self._agg is not None:
            QTimer.singleShot(25, self.fit_active_canvas)

    def hideEvent(self, event) -> None:
        self._suggestion_popup.hide()
        super().hideEvent(event)

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        if hasattr(self, "s2_wordbank_card") and self.s2_wordbank_card.isVisible():
            self._update_wordbank_height()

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
        self._emit_state_changed()

    def fit_active_canvas(self) -> None:
        if self._agg is None:
            return
        if self._stage_index == 0:
            self.s1_canvas.fit_to_screen()
        else:
            self.s2_canvas.fit_to_screen()

    def refresh_theme(self) -> None:
        is_dark = self._is_dark()
        self._suggestion_popup.apply_theme(is_dark)
        self._apply_slot_card_themes()
        self.s1_feedback_view.setHtml(render_feedback_html(self._s1_feedback_md, is_dark=is_dark))
        self.s2_feedback_view.setHtml(render_feedback_html(self._s2_feedback_md, is_dark=is_dark))

    def _apply_slot_card_themes(self) -> None:
        is_dark = self._is_dark()
        for nid, card in self._slot_cards.items():
            path_lbl = self._slot_path_labels.get(nid)
            depth = self._slot_depths.get(nid, 1)
            if path_lbl is not None:
                _style_cloze_slot_card(card, path_lbl, depth, is_dark=is_dark)

    def cleanup(self) -> None:
        self._suggestion_popup.hide()
        self._ctx.coordinator.release_task(self._ai_task_name)
        self._ctx.coordinator.release_task(self._ai_wb_task_name)
        if self._focus_conn_connected:
            app_inst = QApplication.instance()
            if app_inst is not None:
                try:
                    app_inst.focusChanged.disconnect(self._on_app_focus_changed)
                except Exception:
                    pass
            self._focus_conn_connected = False

    def _is_dark(self) -> bool:
        if self.window() is not self:
            return bool(isDarkTheme())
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
    def _on_user_reset_stage1(self) -> None:
        self.reset_stage1_skeleton()
        self._emit_state_changed()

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
        self._emit_state_changed()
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
        self._emit_state_changed()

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
            self._emit_state_changed()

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
    @staticmethod
    def _apply_blank_status_style(edit: QLineEdit, status: str) -> None:
        if status == "correct":
            edit.setStyleSheet(
                "QLineEdit { border: 1.5px solid #16A34A; background-color: rgba(22, 163, 74, 0.12); }"
            )
        elif status == "partial":
            edit.setStyleSheet(
                "QLineEdit { border: 1.5px solid #D97706; background-color: rgba(217, 119, 6, 0.12); }"
            )
        elif status == "wrong":
            edit.setStyleSheet(
                "QLineEdit { border: 1.5px solid #DC2626; background-color: rgba(220, 38, 38, 0.12); }"
            )
        else:
            edit.setStyleSheet("")

    def _wordbank_default_title(self) -> str:
        if self._wb_ai_extra_count > 0:
            return f"🎲 Ngân hàng từ (Tự động + AI +{self._wb_ai_extra_count} từ) — bấm để mở rộng:"
        return "🎲 Ngân hàng từ (Tự động) — bấm để mở rộng hoặc chọn 🤖 AI tạo từ:"

    def _on_app_focus_changed(self, _old: QWidget | None, new: QWidget | None) -> None:
        if not self._wordbank_expanded or not self.s2_wordbank_card.isVisible():
            return
        if new is None or (
            new is not self.s2_wordbank_card and not self.s2_wordbank_card.isAncestorOf(new)
        ):
            self._set_wordbank_expanded(False)

    def _set_wordbank_expanded(self, expanded: bool) -> None:
        flag = bool(expanded)
        if self._wordbank_expanded == flag:
            self._update_wordbank_height()
            return
        self._wordbank_expanded = flag
        self.s2_wb_expand_btn.setText("⤡" if flag else "⤢")
        self.s2_wb_expand_btn.setToolTip(
            "Thu gọn Ngân hàng từ" if flag else "Mở rộng xem tất cả từ"
        )
        self._update_wordbank_height()

    def _update_wordbank_height(self) -> None:
        avail_w = (
            self._s2_wordbank_scroll.viewport().width()
            or (self.s2_wordbank_card.width() - 28)
            or 380
        )
        avail_w = max(240, avail_w)
        content_h = self._s2_wordbank_layout.heightForWidth(avail_w)
        if content_h <= 0:
            self._s2_wordbank_scroll.setFixedHeight(0)
            return
        if self._wordbank_expanded:
            max_exp = max(160, int(max(360, self.height()) * 0.42))
            target_h = min(content_h + 10, max_exp)
        else:
            target_h = min(content_h + 6, 72)
        self._s2_wordbank_scroll.setFixedHeight(max(0, target_h))

    def eventFilter(self, watched: QObject, event: QEvent) -> bool:  # noqa: N802
        ev_type = event.type()
        if isinstance(watched, QLineEdit) and watched.property("slotNodeId"):
            if ev_type == QEvent.Type.FocusIn:
                self._active_blank_edit = watched
                if self.s2_wordbank_card.isVisible():
                    self._set_wordbank_expanded(False)
                if watched.text().strip():
                    self._update_blank_suggestions(watched, watched.text())
                else:
                    self._suggestion_popup.hide()
            elif ev_type == QEvent.Type.FocusOut:
                self._suggestion_popup.hide()
            elif ev_type == QEvent.Type.KeyPress and self._suggestion_popup.isVisible():
                key = event.key()  # type: ignore[attr-defined]
                if key == Qt.Key.Key_Down:
                    self._suggestion_popup.step_selection(1)
                    return True
                if key == Qt.Key.Key_Up:
                    self._suggestion_popup.step_selection(-1)
                    return True
                if key == Qt.Key.Key_Escape:
                    self._suggestion_popup.hide()
                    return True
                if key in (Qt.Key.Key_Return, Qt.Key.Key_Enter, Qt.Key.Key_Tab):
                    cur_item = self._suggestion_popup.currentItem()
                    if cur_item is not None and (cur_item.flags() & Qt.ItemFlag.ItemIsEnabled):
                        term = str(cur_item.data(Qt.ItemDataRole.UserRole) or "")
                        if term:
                            self._on_suggestion_chosen(term)
                            return True
        elif watched.property("isWordBankArea"):
            if ev_type in (QEvent.Type.MouseButtonPress, QEvent.Type.FocusIn):
                if self.s2_wordbank_card.isVisible():
                    self._set_wordbank_expanded(True)
                    if ev_type == QEvent.Type.MouseButtonPress:
                        self.s2_wordbank_card.setFocus(Qt.FocusReason.MouseFocusReason)
        return super().eventFilter(watched, event)

    def _on_stage2_mode_changed(self, _index: int = 0) -> None:
        self._suggestion_popup.hide()
        self._s2_blank_answers.clear()
        self._s2_answers.clear()
        self._slot_hint_levels.clear()
        self._s2_result = None
        self._rebuild_stage2_slots()
        self._emit_state_changed()

    def _toggle_wordbank(self, checked: bool) -> None:
        self.s2_wordbank_card.setVisible(checked)
        if checked:
            self._wordbank_expanded = False
            self.s2_wb_expand_btn.setText("⤢")
            self._rebuild_wordbank_pills()
            QTimer.singleShot(0, self._update_wordbank_height)
        else:
            self._wordbank_expanded = False
        self._emit_state_changed()

    def _rebuild_wordbank_index(self) -> None:
        self._wordbank_terms.clear()
        self._wordbank_total_counts.clear()
        self._wordbank_norm_unique_key.clear()
        terms: list[str] = []
        counts: dict[str, int] = {}
        for slot in self._s2_slots:
            if slot.cloze_blanks:
                for b in slot.cloze_blanks:
                    ans = b.answer.strip()
                    key = ans.casefold()
                    if ans:
                        if key not in counts:
                            counts[key] = 1
                            terms.append(ans)
                        else:
                            counts[key] += 1
            else:
                for t in slot.blank_terms:
                    ans = t.strip()
                    key = ans.casefold()
                    if ans:
                        if key not in counts:
                            counts[key] = 1
                            terms.append(ans)
                        else:
                            counts[key] += 1

        self._wb_auto_count = len(terms)
        ai_terms = list(self._agg.word_bank) if self._agg is not None else []
        extra_count = 0
        for raw_t in ai_terms:
            ans = raw_t.strip()
            key = ans.casefold()
            if ans and key not in counts:
                counts[key] = 1
                terms.append(ans)
                extra_count += 1
        self._wb_ai_extra_count = extra_count
        self._wordbank_total_counts = counts

        norm_buckets: dict[str, list[str]] = {}
        for word in terms:
            nw = normalize_vi_search(word)
            self._wordbank_terms.append((word, nw))
            norm_buckets.setdefault(nw, []).append(word.casefold())
        self._wordbank_norm_unique_key = {
            nw: keys[0] for nw, keys in norm_buckets.items() if nw and len(keys) == 1
        }

    def _compute_wordbank_used_counts(self) -> dict[str, int]:
        used: dict[str, int] = {}
        for ans_list in self._s2_blank_answers.values():
            for raw_val in ans_list:
                cleaned = raw_val.strip()
                if not cleaned:
                    continue
                k = cleaned.casefold()
                if k in self._wordbank_total_counts:
                    used[k] = used.get(k, 0) + 1
                else:
                    uniq_k = self._wordbank_norm_unique_key.get(normalize_vi_search(cleaned))
                    if uniq_k is not None:
                        used[uniq_k] = used.get(uniq_k, 0) + 1
        return used

    def _rebuild_wordbank_pills(self) -> None:
        self._wordbank_pills.clear()
        _safe_clear_layout(self._s2_wordbank_layout)
        self._s2_wb_empty_lbl.setVisible(False)
        self._rebuild_wordbank_index()

        if not self._wordbank_terms:
            empty_lbl = QLabel("Chưa có cụm từ gợi ý trong phạm vi đang chọn.")
            empty_lbl.setObjectName("mutedLabel")
            self._s2_wordbank_layout.addWidget(empty_lbl)
            self.s2_wb_title_lbl.setText(self._wordbank_default_title())
            self._update_wordbank_height()
            return

        shuffled = list(self._wordbank_terms)
        random.shuffle(shuffled)
        for word, word_norm in shuffled:
            pill = QPushButton(word)
            pill.setCursor(Qt.CursorShape.PointingHandCursor)
            pill.clicked.connect(lambda _c, w=word, btn=pill: self._insert_wordbank_term(w, btn))
            self._s2_wordbank_layout.addWidget(pill)
            self._wordbank_pills.append((word, word_norm, pill))

        self.s2_wb_title_lbl.setText(self._wordbank_default_title())
        self._refresh_wordbank_counts(update_layout=False)
        self._s2_wordbank_layout.invalidate()
        self._s2_wordbank_host.updateGeometry()
        self._update_wordbank_height()
        self.s2_wordbank_card.updateGeometry()

    def _refresh_wordbank_counts(self, *, update_layout: bool = True) -> None:
        if not self._wordbank_pills:
            return
        used = self._compute_wordbank_used_counts()

        changed = False
        for word, _term_norm, pill in self._wordbank_pills:
            key = word.casefold()
            total = self._wordbank_total_counts.get(key, 1)
            remaining = max(0, total - used.get(key, 0))
            new_label = f"{word} ({remaining})" if remaining >= 2 else word
            if pill.text() != new_label:
                pill.setText(new_label)
                pill.adjustSize()
                changed = True
            should_enable = remaining > 0
            if pill.isEnabled() != should_enable:
                pill.setEnabled(should_enable)
            if remaining == 0:
                pill.setToolTip(f"Đã dùng đủ '{word}' ({total}/{total} lần)")
            elif total >= 2:
                pill.setToolTip(
                    f"Bấm để điền '{word}' vào ô đang chọn (còn {remaining}/{total} lần)"
                )
            else:
                pill.setToolTip(f"Bấm để điền '{word}' vào ô đang chọn")

        if changed and update_layout:
            self._s2_wordbank_layout.invalidate()
            self._s2_wordbank_host.updateGeometry()
            self._update_wordbank_height()

    def _match_suggestions(self, query: str) -> list[tuple[str, str, int]]:
        q = query.strip()
        if not q or not self._wordbank_terms:
            return []

        q_fold = q.casefold()
        q_norm = normalize_vi_search(q)
        q_tokens = [tok for tok in q_norm.split() if tok]
        has_diacritics = q_fold != q_norm

        accented = (
            [(w, wn) for w, wn in self._wordbank_terms if q_fold in w.casefold()]
            if has_diacritics
            else []
        )
        if has_diacritics and accented:
            matched_pairs = accented
        else:
            matched_pairs = [
                (w, wn)
                for w, wn in self._wordbank_terms
                if (q_norm in wn) or (bool(q_tokens) and all(tok in wn for tok in q_tokens))
            ]

        if not matched_pairs:
            return []

        # Hide popup when user has finished typing the exact only matching term (or completed term)
        if len(matched_pairs) == 1:
            only_w, only_wn = matched_pairs[0]
            if only_w.casefold() == q_fold or (not has_diacritics and only_wn == q_norm):
                return []

        used = self._compute_wordbank_used_counts()

        def sort_key(pair: tuple[str, str]) -> tuple[int, int, str]:
            w, wn = pair
            k = w.casefold()
            tot = self._wordbank_total_counts.get(k, 1)
            rem = max(0, tot - used.get(k, 0))
            is_exhausted = 1 if rem <= 0 else 0
            is_prefix = 0 if (w.casefold().startswith(q_fold) or wn.startswith(q_norm)) else 1
            return (is_exhausted, is_prefix, wn)

        entries: list[tuple[str, str, int]] = []
        for word, _wn in sorted(matched_pairs, key=sort_key):
            key = word.casefold()
            tot = self._wordbank_total_counts.get(key, 1)
            rem = max(0, tot - used.get(key, 0))
            label = f"{word} ({rem})" if rem >= 2 else word
            entries.append((word, label, rem))
        return entries

    def _update_blank_suggestions(self, edit: QLineEdit, query: str) -> None:
        if not self.isVisible() or not edit.isVisible():
            self._suggestion_popup.hide()
            return
        entries = self._match_suggestions(query)
        if entries:
            self._suggestion_popup.show_for_edit(edit, entries)
        else:
            self._suggestion_popup.hide()

    def _on_suggestion_chosen(self, term: str) -> None:
        self._suggestion_popup.hide()
        self._insert_wordbank_term(term)

    def _insert_wordbank_term(self, term: str, pill: QPushButton | None = None) -> None:
        target = self._active_blank_edit
        if target is None or not target.property("slotNodeId"):
            # Fallback: first empty blank across ordered slots, or very first blank
            first_any: QLineEdit | None = None
            for slot in self._s2_slots:
                for ed in self._slot_blank_inputs.get(slot.node_id, []):
                    if first_any is None:
                        first_any = ed
                    if not ed.text().strip():
                        target = ed
                        break
                if target is not None:
                    break
            if target is None:
                target = first_any

        if target is None:
            return
        nid = str(target.property("slotNodeId") or "")
        b_idx = int(target.property("blankIdx") or 0)
        target.setText(term)
        self._suggestion_popup.hide()
        if nid:
            self._focus_next_blank(nid, b_idx)
        if self.s2_wordbank_card.isVisible():
            self._refresh_wordbank_counts(update_layout=True)
            self._set_wordbank_expanded(False)

    def _request_ai_wordbank(self) -> None:
        if self._agg is None or not self._s2_slots:
            return
        auto_terms = [
            b.answer.strip()
            for slot in self._s2_slots
            for b in slot.cloze_blanks
            if b.answer.strip()
        ]
        prompt_text = build_ai_wordbank_prompt(
            self._agg.title,
            self._max_depth,
            self._s2_slots,
            existing_terms=auto_terms,
        )
        cfg = AIProviderConfig(
            provider=str(self._ctx.config.get("ai_provider", "none")),
            api_key=str(self._ctx.config.get("ai_api_key", "")),
            base_url=str(self._ctx.config.get("ai_base_url", "")),
            model=str(self._ctx.config.get("ai_model", "")),
        )
        if not cfg.is_configured():
            self._open_ai_wordbank_dialog(prompt_text)
            return

        stop_evt = self._ctx.coordinator.try_acquire_task(self._ai_wb_task_name)
        if stop_evt is None:
            return

        self.s2_wb_ai_btn.setEnabled(False)
        self.s2_score_lbl.setText("🤖 Đang nhờ AI tạo Ngân hàng từ & từ gây nhiễu...")

        def _task(_evt, _emit_prog):
            return invoke_ai_provider(cfg, prompt_text)

        worker = BackgroundWorker(_task, stop_event=stop_evt)
        worker.signals.finished.connect(self._on_ai_wordbank_success)
        worker.signals.error.connect(lambda err: self._on_ai_wordbank_error(err, prompt_text))
        QThreadPool.globalInstance().start(worker)

    def _apply_saved_ai_wordbank(self, terms: list[str]) -> None:
        if self._agg is None:
            return
        cleaned = self._ctx.mindmap_service.save_mindmap_word_bank(self._agg.mindmap_id, terms)
        self._agg.word_bank = cleaned
        if not self.s2_wordbank_btn.isChecked():
            self.s2_wordbank_btn.setChecked(True)
        else:
            self._rebuild_wordbank_pills()
        self._set_wordbank_expanded(True)

    def _on_ai_wordbank_success(self, response_text: str) -> None:
        self._ctx.coordinator.release_task(self._ai_wb_task_name)
        self.s2_wb_ai_btn.setEnabled(True)
        terms = parse_ai_wordbank_response(str(response_text))
        if not terms:
            self.s2_score_lbl.setText("⚠️ AI trả về chưa đúng định dạng danh sách từ")
            return
        self._apply_saved_ai_wordbank(terms)
        self.s2_score_lbl.setText(f"🤖 Đã lưu Ngân hàng từ AI (+{self._wb_ai_extra_count} từ mới)")

    def _on_ai_wordbank_error(self, err_msg: str, prompt_text: str) -> None:
        self._ctx.coordinator.release_task(self._ai_wb_task_name)
        self.s2_wb_ai_btn.setEnabled(True)
        self.s2_score_lbl.setText("⚠️ Không gọi được AI API — dùng chế độ Copy Prompt")
        QMessageBox.information(
            self,
            "Chuyển sang chế độ Copy Prompt",
            f"Không thể gọi AI API trực tiếp ({err_msg}).\nBạn có thể copy Prompt miễn phí trong hộp thoại vừa mở.",
        )
        self._open_ai_wordbank_dialog(prompt_text)

    def _open_ai_wordbank_dialog(self, prompt_text: str) -> None:
        dlg = _AIWordBankDialog(prompt_text, self)
        if dlg.exec() != QDialog.DialogCode.Accepted:
            return
        if dlg.clear_requested:
            self._apply_saved_ai_wordbank([])
            self.s2_score_lbl.setText("↺ Đã xóa từ AI — chỉ dùng Ngân hàng từ tự động")
            return
        raw = dlg.editor.toPlainText().strip()
        if not raw:
            return
        terms = parse_ai_wordbank_response(raw)
        if not terms:
            QMessageBox.warning(
                self,
                "Không tách được từ",
                "Không nhận diện được danh sách từ từ nội dung bạn dán. Hãy dán JSON hoặc danh sách mỗi dòng một cụm từ.",
            )
            return
        self._apply_saved_ai_wordbank(terms)
        self.s2_score_lbl.setText(f"🤖 Đã lưu Ngân hàng từ AI (+{self._wb_ai_extra_count} từ mới)")

    def _focus_next_blank(self, node_id: str, blank_idx: int) -> bool:
        ordered: list[QLineEdit] = []
        current_pos = -1
        for slot in self._s2_slots:
            for idx, ed in enumerate(self._slot_blank_inputs.get(slot.node_id, [])):
                if slot.node_id == node_id and idx == blank_idx:
                    current_pos = len(ordered)
                ordered.append(ed)
        if current_pos >= 0 and current_pos + 1 < len(ordered):
            nxt = ordered[current_pos + 1]
            nxt.setFocus()
            self._active_blank_edit = nxt
            return True
        return False

    def _clear_slot_widgets(self) -> None:
        self._slot_inputs.clear()
        self._slot_blank_inputs.clear()
        self._slot_status_labels.clear()
        self._slot_hint_labels.clear()
        self._slot_hint_levels.clear()
        self._slot_cards.clear()
        self._slot_path_labels.clear()
        self._slot_depths.clear()
        self._active_blank_edit = None
        _safe_clear_layout(self._s2_slots_layout)

    def _rebuild_stage2_slots(self) -> None:
        self._clear_slot_widgets()
        if self._agg is None:
            return
        blank_mode = str(self.s2_mode_combo.currentData() or "cloze_smart")
        self._s2_slots = build_fill_slots(
            self._agg.nodes,
            self._agg.root_node_id,
            max_depth=self._max_depth,
            blank_mode=blank_mode,
        )
        self._s2_result = None

        if not self._s2_slots:
            self._sync_stage2_canvas()
            lbl = QLabel("Mindmap này chưa có nhánh con trong cấp độ đã chọn.")
            lbl.setObjectName("mutedLabel")
            self._s2_slots_layout.addWidget(lbl)
            self._s2_slots_layout.addStretch(1)
            self.s2_score_lbl.setText("Không có nhánh để điền")
            if self.s2_wordbank_card.isVisible():
                self._rebuild_wordbank_pills()
            return

        for slot in self._s2_slots:
            blank_count = max(1, len(slot.cloze_blanks))
            existing_b = self._s2_blank_answers.get(slot.node_id)
            if existing_b is None or len(existing_b) != blank_count:
                self._s2_blank_answers[slot.node_id] = (list(existing_b or []) + [""] * blank_count)[
                    :blank_count
                ]

            card = QFrame()
            card.setObjectName("clozeSlotCard")
            c_lay = QVBoxLayout(card)
            c_lay.setContentsMargins(12, 8, 10, 8)
            c_lay.setSpacing(6)

            hdr = QHBoxLayout()
            hdr.setSpacing(6)
            path_lbl = QLabel(f"{slot.path_label}  •  Cấp {slot.depth}")
            _style_cloze_slot_card(card, path_lbl, slot.depth, is_dark=self._is_dark())
            self._slot_path_labels[slot.node_id] = path_lbl
            self._slot_depths[slot.node_id] = slot.depth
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
            hint_btn.setToolTip(
                "Bấm liên tiếp để xem gợi ý 3 mức: Mức 1 (Chữ cái đầu) → Mức 2 (Mở rộng) → Mức 3 (Lộ đáp án)"
            )
            hint_btn.clicked.connect(lambda _c, sid=slot.node_id: self._toggle_single_hint(sid))
            hdr.addWidget(hint_btn)
            c_lay.addLayout(hdr)

            slot_edits: list[QLineEdit] = []
            b_vals = self._s2_blank_answers[slot.node_id]

            if slot.cloze_mode == "blank" or not slot.cloze_segments:
                tpl_lbl = QLabel(slot.sentence_template)
                tpl_lbl.setObjectName("mutedLabel")
                tpl_lbl.setWordWrap(True)
                c_lay.addWidget(tpl_lbl)

                edit = QLineEdit()
                ph = slot.cloze_blanks[0].placeholder if slot.cloze_blanks else "Tự nhớ nội dung..."
                edit.setPlaceholderText(ph)
                edit.setProperty("slotNodeId", slot.node_id)
                edit.setProperty("blankIdx", 0)
                edit.installEventFilter(self)
                if b_vals[0]:
                    edit.blockSignals(True)
                    edit.setText(b_vals[0])
                    edit.blockSignals(False)
                edit.textChanged.connect(
                    lambda txt, sid=slot.node_id, bi=0: self._on_blank_text_changed(sid, bi, txt)
                )
                edit.returnPressed.connect(
                    lambda sid=slot.node_id, bi=0: self._focus_next_blank(sid, bi)
                )
                c_lay.addWidget(edit)
                slot_edits.append(edit)
            else:
                flow_host = QWidget()
                flow_lay = FlowLayout(flow_host, margin=0, h_spacing=5, v_spacing=6)
                for seg in slot.cloze_segments:
                    if not seg.is_blank:
                        cleaned_chunk = seg.text.strip()
                        if not cleaned_chunk:
                            continue
                        # Split long text chunks into <= 3-word labels so FlowLayout wraps cleanly around blanks
                        words_seg = cleaned_chunk.split()
                        for pos in range(0, len(words_seg), 3):
                            piece = " ".join(words_seg[pos : pos + 3])
                            lbl_seg = QLabel(piece)
                            lbl_seg.setStyleSheet("font-weight: 600;")
                            lbl_seg.setAlignment(
                                Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft
                            )
                            flow_lay.addWidget(lbl_seg)
                    else:
                        b_idx = seg.blank_index
                        b_item = slot.cloze_blanks[b_idx]
                        b_edit = QLineEdit()
                        b_edit.setPlaceholderText(b_item.placeholder)
                        b_edit.setToolTip(f"Ô trống [{b_idx + 1}] — nhấn Enter để chuyển tiếp")
                        # Size blank width cleanly to expected answer / placeholder hint length
                        ref_len = max(len(b_item.answer), min(18, len(b_item.placeholder)))
                        min_w = max(92, min(280, ref_len * 9 + 30))
                        b_edit.setMinimumWidth(min_w)
                        b_edit.setMaximumWidth(min(360, min_w + 80))
                        b_edit.setProperty("slotNodeId", slot.node_id)
                        b_edit.setProperty("blankIdx", b_idx)
                        b_edit.installEventFilter(self)
                        if b_idx < len(b_vals) and b_vals[b_idx]:
                            b_edit.blockSignals(True)
                            b_edit.setText(b_vals[b_idx])
                            b_edit.blockSignals(False)
                        b_edit.textChanged.connect(
                            lambda txt, sid=slot.node_id, bi=b_idx: self._on_blank_text_changed(
                                sid, bi, txt
                            )
                        )
                        b_edit.returnPressed.connect(
                            lambda sid=slot.node_id, bi=b_idx: self._focus_next_blank(sid, bi)
                        )
                        flow_lay.addWidget(b_edit)
                        slot_edits.append(b_edit)
                c_lay.addWidget(flow_host)

            hint_lbl = QLabel("")
            hint_lbl.setObjectName("mutedLabel")
            hint_lbl.setWordWrap(True)
            hint_lbl.setVisible(False)
            self._slot_hint_labels[slot.node_id] = hint_lbl
            c_lay.addWidget(hint_lbl)

            if slot_edits:
                self._slot_blank_inputs[slot.node_id] = slot_edits
                self._slot_inputs[slot.node_id] = slot_edits[0]
            self._slot_cards[slot.node_id] = card
            self._s2_slots_layout.addWidget(card)

        self._s2_slots_layout.addStretch(1)
        self._rebuild_wordbank_index()
        if self.s2_wordbank_card.isVisible():
            self._rebuild_wordbank_pills()
        self._sync_stage2_canvas()
        self.s2_score_lbl.setText(
            f"Sẵn sàng: {len(self._s2_slots)} nhánh ({depth_level_label(self._max_depth)})"
        )
        self._set_s2_feedback(
            f"### ✍️ Bước 2: Điền ý Cloze thông minh ({depth_level_label(self._max_depth)})\n"
            f"- Có **{len(self._s2_slots)} nhánh** cần hoàn thiện theo cụm từ & số liệu trọng tâm.\n"
            "- Mẹo học nhanh: bấm **`🎲 Ngân hàng từ`** để hiện các cụm từ gợi ý, hoặc bấm **`💡`** từng nhánh để xem gợi ý 3 mức tăng dần.\n"
            "- Khi hoàn tất hãy bấm **`✅ Chấm Offline`** để kiểm tra từng ô trống, hoặc bấm **`🤖 Nhờ AI chấm`** / **`📋 Copy Prompt AI`** để AI giải thích chuyên sâu."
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
                b_list = self._s2_blank_answers.get(nid, [])
                any_filled = any(x.strip() for x in b_list)
                filled_str = render_filled_sentence(slot, b_list) if (slot and any_filled) else ""
                ans = filled_str or self._s2_answers.get(nid, "").strip()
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

    def _on_blank_text_changed(self, node_id: str, blank_idx: int, text: str) -> None:
        slot = next((s for s in self._s2_slots if s.node_id == node_id), None)
        b_count = max(1, len(slot.cloze_blanks)) if slot else 1
        arr = self._s2_blank_answers.setdefault(node_id, [""] * b_count)
        while len(arr) < b_count:
            arr.append("")
        arr[blank_idx] = text

        any_filled = any(x.strip() for x in arr)
        filled_text = render_filled_sentence(slot, arr) if (slot and any_filled) else ""
        self._s2_answers[node_id] = filled_text

        edits = self._slot_blank_inputs.get(node_id, [])
        if 0 <= blank_idx < len(edits):
            ed = edits[blank_idx]
            self._active_blank_edit = ed
            self._apply_blank_status_style(ed, "")
            ed.setToolTip(f"Ô trống [{blank_idx + 1}] — nhấn Enter để chuyển tiếp")
            if self._wordbank_pills:
                self._refresh_wordbank_counts(update_layout=self.s2_wordbank_card.isVisible())
            self._update_blank_suggestions(ed, text)
        elif self._wordbank_pills:
            self._refresh_wordbank_counts(update_layout=self.s2_wordbank_card.isVisible())

        if node_id in self.s2_ctrl.nodes:
            self.s2_ctrl.nodes[node_id].title = (
                filled_text if filled_text else (slot.path_label if slot else "______")
            )
            self.s2_scene.rebuild()
        self._emit_state_changed()

    def _on_slot_text_changed(self, node_id: str, text: str) -> None:
        self._on_blank_text_changed(node_id, 0, text)

    def _focus_fill_slot(self, node_id: str) -> None:
        self.s2_ctrl.select_node(node_id)
        self.s2_scene.rebuild()
        edit = self._slot_inputs.get(node_id)
        card = self._slot_cards.get(node_id)
        if card is not None:
            self.s2_slots_scroll.ensureWidgetVisible(card)
        if edit is not None:
            edit.setFocus()
            self._active_blank_edit = edit
            if self.s2_wordbank_card.isVisible():
                self._set_wordbank_expanded(False)
            if edit.text().strip():
                self._update_blank_suggestions(edit, edit.text())
            else:
                self._suggestion_popup.hide()

    def _apply_hint_level(self, slot: BranchFillSlot, level: int) -> None:
        lbl = self._slot_hint_labels.get(slot.node_id)
        if lbl is None:
            return
        self._slot_hint_levels[slot.node_id] = level
        if level <= 0:
            lbl.setVisible(False)
            return

        blanks = slot.cloze_blanks
        if level == 1:
            parts = [f"[{b.index + 1}] {b.first_letter_hint}" for b in blanks]
            lbl.setText(f"💡 Mức 1 (Chữ cái đầu): {'  •  '.join(parts)}")
        elif level == 2:
            parts = [f"[{b.index + 1}] {b.medium_hint}" for b in blanks]
            lbl.setText(f"💡 Mức 2 (Mở rộng): {'  •  '.join(parts)}")
        else:
            parts = [f"[{b.index + 1}] {b.answer}" for b in blanks]
            extra = (
                f"  |  Từ khóa: {', '.join(slot.keywords[:4])}"
                if slot.keywords
                else ""
            )
            lbl.setText(f"🔓 Mức 3 (Đáp án): {'  •  '.join(parts)}{extra}")
        lbl.setVisible(True)

    def _toggle_single_hint(self, node_id: str) -> None:
        slot = next((s for s in self._s2_slots if s.node_id == node_id), None)
        if slot is None:
            return
        next_lvl = (self._slot_hint_levels.get(node_id, 0) + 1) % 4
        self._apply_hint_level(slot, next_lvl)

    def _reveal_all_slot_hints(self) -> None:
        if not self._s2_slots:
            return
        cur_max = max((self._slot_hint_levels.get(s.node_id, 0) for s in self._s2_slots), default=0)
        next_lvl = (cur_max + 1) % 4
        for slot in self._s2_slots:
            self._apply_hint_level(slot, next_lvl)

    def _clear_stage2_answers(self) -> None:
        self._suggestion_popup.hide()
        self._s2_answers.clear()
        self._s2_blank_answers.clear()
        self._s2_result = None
        for edits in self._slot_blank_inputs.values():
            for edit in edits:
                edit.blockSignals(True)
                edit.clear()
                self._apply_blank_status_style(edit, "")
                edit.blockSignals(False)
        for lbl in self._slot_status_labels.values():
            lbl.setText("")
        for slot in self._s2_slots:
            self._apply_hint_level(slot, 0)
        if self.s2_wordbank_card.isVisible():
            self._rebuild_wordbank_pills()
        self._sync_stage2_canvas(fit_view=False)
        self.s2_score_lbl.setText(f"Đã xóa bài làm — {len(self._s2_slots)} nhánh sẵn sàng")
        self._emit_state_changed()

    def check_fill_offline(self) -> FillCheckResult | None:
        if self._agg is None or not self._s2_slots:
            return None
        res = evaluate_fill_answers(
            self._s2_slots,
            self._s2_answers,
            blank_answers=self._s2_blank_answers,
        )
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

            edits = self._slot_blank_inputs.get(ev.node_id, [])
            for br in ev.blank_results:
                if 0 <= br.blank_index < len(edits):
                    self._apply_blank_status_style(edits[br.blank_index], br.status)
                    edits[br.blank_index].setToolTip(br.feedback)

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
            self._s2_result = evaluate_fill_answers(
                self._s2_slots,
                self._s2_answers,
                blank_answers=self._s2_blank_answers,
            )
        return build_ai_review_prompt(
            self._agg.title,
            self._max_depth,
            self._s2_slots,
            self._s2_answers,
            blank_answers=self._s2_blank_answers,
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
