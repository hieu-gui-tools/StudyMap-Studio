"""Flashcards Page: Auto-generate from Mindmap, Flip Card Reviewer & FSRS Spaced Repetition."""

from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QFormLayout,
    QFrame,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from study_map_studio.learning.flashcards import FlashcardItem
from study_map_studio.learning.spaced_repetition import FSRSScheduler
from study_map_studio.ui.context import AppContext
from study_map_studio.ui.widgets.adaptive_button import AdaptivePushButton
from study_map_studio.ui.widgets.page_header import PageHeaderBar


class _FlashcardDialog(QDialog):
    def __init__(self, parent: QWidget | None = None, front: str = "", back: str = "") -> None:
        super().__init__(parent)
        self.setWindowTitle("Thẻ Flashcard")
        self.setMinimumWidth(460)
        lay = QVBoxLayout(self)
        form = QFormLayout()
        self.front_edit = QPlainTextEdit(front)
        self.front_edit.setMaximumHeight(90)
        self.back_edit = QPlainTextEdit(back)
        self.back_edit.setMaximumHeight(130)
        form.addRow("Mặt trước (Câu hỏi) *:", self.front_edit)
        form.addRow("Mặt sau (Đáp án) *:", self.back_edit)
        lay.addLayout(form)
        btns = QHBoxLayout()
        btns.addStretch(1)
        c_btn = QPushButton("Hủy")
        c_btn.clicked.connect(self.reject)
        s_btn = QPushButton("Lưu thẻ")
        s_btn.setObjectName("primaryBtn")
        s_btn.clicked.connect(self._ok)
        btns.addWidget(c_btn)
        btns.addWidget(s_btn)
        lay.addLayout(btns)

    def _ok(self) -> None:
        if not self.front_edit.toPlainText().strip() or not self.back_edit.toPlainText().strip():
            QMessageBox.warning(self, "Thiếu nội dung", "Vui lòng nhập đủ Mặt trước và Mặt sau.")
            return
        self.accept()


class FlashcardsPage(QWidget):
    """FSRS Flashcards Deck & Mindmap Auto-Generator."""

    open_search_requested = Signal()

    def __init__(self, ctx: AppContext, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._ctx = ctx
        self.setObjectName("flashcardsPage")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)

        self._cards: list[FlashcardItem] = []
        self._due_queue: list[FlashcardItem] = []
        self._flipped = False

        outer = QVBoxLayout(self)
        outer.setContentsMargins(18, 14, 18, 14)
        outer.setSpacing(12)

        self.header = PageHeaderBar(
            title="Thẻ Ghi Nhớ (Flashcards && FSRS)",
            subtitle="Tự động tạo thẻ từ Mindmap và ôn tập ngắt quãng khoa học theo thuật toán FSRS.",
            breadcrumb="StudyMap Studio  ›  Flashcards",
        )
        self.header.search_requested.connect(self.open_search_requested.emit)
        outer.addWidget(self.header)

        top_bar = QFrame()
        top_bar.setObjectName("SectionCard")
        tb_lay = QHBoxLayout(top_bar)
        tb_lay.setContentsMargins(14, 10, 14, 10)
        tb_lay.setSpacing(8)

        tb_lay.addWidget(QLabel("Nguồn Mindmap:"))
        self.mm_combo = QComboBox()
        self.mm_combo.setMinimumWidth(220)
        self.mm_combo.currentIndexChanged.connect(lambda _i: self.refresh_cards())
        tb_lay.addWidget(self.mm_combo, 1)

        self.hard_only_chk = QCheckBox("Chỉ thẻ khó")
        self.hard_only_chk.toggled.connect(lambda _c: self.refresh_cards())
        tb_lay.addWidget(self.hard_only_chk)

        gen_btn = AdaptivePushButton("⚡ Tạo từ Mindmap")
        gen_btn.setObjectName("primaryBtn")
        gen_btn.clicked.connect(self._generate_from_mindmap)
        add_btn = AdaptivePushButton("➕ Thêm thẻ")
        add_btn.clicked.connect(self._add_card_dialog)
        tb_lay.addWidget(gen_btn)
        tb_lay.addWidget(add_btn)
        outer.addWidget(top_bar)

        self.tabs = QTabWidget()
        outer.addWidget(self.tabs, 1)

        # --- Tab 1: FSRS Review Deck ---
        rev_tab = QWidget()
        rev_lay = QVBoxLayout(rev_tab)
        rev_lay.setContentsMargins(18, 16, 18, 16)
        rev_lay.setSpacing(12)

        self.queue_lbl = QLabel("Đang chờ ôn: 0 thẻ")
        self.queue_lbl.setObjectName("badgePill")
        rev_lay.addWidget(self.queue_lbl, alignment=Qt.AlignmentFlag.AlignLeft)

        self.card_frame = QFrame()
        self.card_frame.setObjectName("SectionCard")
        self.card_frame.setMinimumHeight(260)
        cf_lay = QVBoxLayout(self.card_frame)
        cf_lay.setContentsMargins(28, 24, 28, 24)
        cf_lay.setSpacing(14)

        self.card_side_lbl = QLabel("MẶT TRƯỚC")
        self.card_side_lbl.setObjectName("mutedLabel")
        self.card_side_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        cf_lay.addWidget(self.card_side_lbl)

        self.card_text_lbl = QLabel("Không có thẻ nào đến hạn ôn tập.")
        self.card_text_lbl.setWordWrap(True)
        self.card_text_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.card_text_lbl.setStyleSheet("font-size: 16px; font-weight: 600;")
        cf_lay.addWidget(self.card_text_lbl, 1)

        flip_row = QHBoxLayout()
        self.flip_btn = AdaptivePushButton("🔄 Lật xem đáp án")
        self.flip_btn.setObjectName("primaryBtn")
        self.flip_btn.clicked.connect(self._flip_card)
        self.mark_hard_btn = AdaptivePushButton("⭐ Đánh dấu khó")
        self.mark_hard_btn.clicked.connect(self._toggle_current_hard)
        flip_row.addStretch(1)
        flip_row.addWidget(self.flip_btn)
        flip_row.addWidget(self.mark_hard_btn)
        flip_row.addStretch(1)
        cf_lay.addLayout(flip_row)
        rev_lay.addWidget(self.card_frame, 1)

        rate_row = QHBoxLayout()
        rate_row.setSpacing(10)
        self.rate_buttons: dict[int, AdaptivePushButton] = {}
        for rating, title, obj_name in (
            (1, "Quên (Again)", "dangerBtn"),
            (2, "Khó (Hard)", "warningBtn"),
            (3, "Nhớ tốt (Good)", "primaryBtn"),
            (4, "Rất dễ (Easy)", "successBtn"),
        ):
            btn = AdaptivePushButton(title)
            btn.setObjectName(obj_name)
            btn.clicked.connect(lambda _c=False, r=rating: self._submit_rating(r))
            self.rate_buttons[rating] = btn
            rate_row.addWidget(btn, 1)
        rev_lay.addLayout(rate_row)
        self.tabs.addTab(rev_tab, "Ôn tập FSRS")

        # --- Tab 2: Manage All Cards ---
        list_tab = QWidget()
        l_lay = QVBoxLayout(list_tab)
        l_lay.setContentsMargins(12, 12, 12, 12)
        l_lay.setSpacing(8)
        self.cards_table = QTableWidget(0, 5)
        self.cards_table.setHorizontalHeaderLabels(
            ["Mặt trước", "Mặt sau", "Mindmap", "Trạng thái FSRS", "Đến hạn"]
        )
        self.cards_table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        self.cards_table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        self.cards_table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.cards_table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        l_lay.addWidget(self.cards_table, 1)

        t_btns = QHBoxLayout()
        edit_btn = QPushButton("✏ Sửa thẻ")
        edit_btn.clicked.connect(self._edit_selected_card)
        del_btn = QPushButton("🗑 Xóa thẻ")
        del_btn.setObjectName("dangerBtn")
        del_btn.clicked.connect(self._delete_selected_card)
        t_btns.addWidget(edit_btn)
        t_btns.addWidget(del_btn)
        t_btns.addStretch(1)
        l_lay.addLayout(t_btns)
        self.tabs.addTab(list_tab, "Danh sách thẻ")

    def refresh_data(self) -> None:
        items = self._ctx.mindmap_service.list_mindmaps(self._ctx.workspace_id)
        cur = self.mm_combo.currentData()
        self.mm_combo.blockSignals(True)
        try:
            self.mm_combo.clear()
            self.mm_combo.addItem("Tất cả Mindmap", None)
            for m in items:
                self.mm_combo.addItem(m.title, m.id)
            if cur:
                idx = self.mm_combo.findData(cur)
                if idx >= 0:
                    self.mm_combo.setCurrentIndex(idx)
        finally:
            self.mm_combo.blockSignals(False)
        self.refresh_cards()

    def refresh_cards(self) -> None:
        mm_id = self.mm_combo.currentData()
        hard_only = self.hard_only_chk.isChecked()
        self._cards = self._ctx.flashcard_service.list_flashcards(
            self._ctx.workspace_id, mindmap_id=mm_id, hard_only=hard_only
        )
        self._due_queue = [c for c in self._cards if c.is_due]
        if not self._due_queue and self._cards:
            # Allow practicing all cards even when none are due yet
            self._due_queue = []

        self._flipped = False
        self._render_current_review_card()
        self._populate_table()

    def _render_current_review_card(self) -> None:
        due_cnt = len(self._due_queue)
        self.queue_lbl.setText(f"Đến hạn ôn: {due_cnt} / Tổng: {len(self._cards)} thẻ")
        has_card = due_cnt > 0
        self.flip_btn.setEnabled(has_card)
        self.mark_hard_btn.setEnabled(has_card)
        for btn in self.rate_buttons.values():
            btn.setEnabled(has_card)

        if not has_card:
            self.card_side_lbl.setText("HOÀN TẤT")
            self.card_text_lbl.setText(
                "Không có thẻ đến hạn! Bấm '⚡ Tạo từ Mindmap' hoặc '➕ Thêm thẻ' để tạo bộ thẻ mới."
            )
            return

        card = self._due_queue[0]
        self.mark_hard_btn.setText("★ Bỏ đánh dấu khó" if card.is_hard else "⭐ Đánh dấu khó")
        if not self._flipped:
            self.card_side_lbl.setText(f"MẶT TRƯỚC • {card.mindmap_title}")
            self.card_text_lbl.setText(card.front)
        else:
            self.card_side_lbl.setText(f"MẶT SAU (ĐÁP ÁN) • {card.mindmap_title}")
            self.card_text_lbl.setText(card.back)

        titles = {1: "Quên", 2: "Khó", 3: "Nhớ tốt", 4: "Rất dễ"}
        for rating, btn in self.rate_buttons.items():
            ivl = FSRSScheduler.preview_interval_label(
                rating=rating,
                fsrs_state=card.fsrs_state,
                stability=card.stability,
                difficulty=card.difficulty,
                reps=card.reps,
                lapses=card.lapses,
            )
            btn.setText(f"{titles[rating]}\n({ivl})")

    def _flip_card(self) -> None:
        if not self._due_queue:
            return
        self._flipped = not self._flipped
        self._render_current_review_card()

    def _submit_rating(self, rating: int) -> None:
        if not self._due_queue:
            return
        card = self._due_queue[0]
        self._ctx.flashcard_service.review_flashcard(card.id, rating)
        self.refresh_cards()

    def _toggle_current_hard(self) -> None:
        if not self._due_queue:
            return
        card = self._due_queue[0]
        card.is_hard = self._ctx.flashcard_service.toggle_hard(card.id)
        self._render_current_review_card()

    def _populate_table(self) -> None:
        self.cards_table.setUpdatesEnabled(False)
        try:
            self.cards_table.setRowCount(len(self._cards))
            for idx, c in enumerate(self._cards):
                it0 = QTableWidgetItem(("★ " if c.is_hard else "") + c.front)
                it0.setData(Qt.ItemDataRole.UserRole, c.id)
                self.cards_table.setItem(idx, 0, it0)
                self.cards_table.setItem(idx, 1, QTableWidgetItem(c.back))
                self.cards_table.setItem(idx, 2, QTableWidgetItem(c.mindmap_title))
                self.cards_table.setItem(idx, 3, QTableWidgetItem(f"{c.fsrs_state} (reps={c.reps})"))
                self.cards_table.setItem(idx, 4, QTableWidgetItem(c.next_due_text))
        finally:
            self.cards_table.setUpdatesEnabled(True)

    def _generate_from_mindmap(self) -> None:
        mm_id = self.mm_combo.currentData()
        if not mm_id:
            all_mm = self._ctx.mindmap_service.list_mindmaps(self._ctx.workspace_id)
            if not all_mm:
                QMessageBox.information(self, "Chưa có Mindmap", "Hãy tạo một Mindmap trước.")
                return
            mm_id = all_mm[0].id
        cnt = self._ctx.flashcard_service.generate_from_mindmap(self._ctx.workspace_id, str(mm_id))
        self.refresh_cards()
        QMessageBox.information(self, "Hoàn tất", f"Đã tạo thêm {cnt} Flashcard mới từ Mindmap.")

    def _add_card_dialog(self) -> None:
        dlg = _FlashcardDialog(self)
        if dlg.exec() == QDialog.DialogCode.Accepted:
            self._ctx.flashcard_service.create_flashcard(
                self._ctx.workspace_id,
                dlg.front_edit.toPlainText(),
                dlg.back_edit.toPlainText(),
                mindmap_id=self.mm_combo.currentData(),
            )
            self.refresh_cards()

    def _edit_selected_card(self) -> None:
        row = self.cards_table.currentRow()
        if row < 0 or row >= len(self._cards):
            return
        card = self._cards[row]
        dlg = _FlashcardDialog(self, front=card.front, back=card.back)
        if dlg.exec() == QDialog.DialogCode.Accepted:
            self._ctx.flashcard_service.update_flashcard(
                card.id, dlg.front_edit.toPlainText(), dlg.back_edit.toPlainText()
            )
            self.refresh_cards()

    def _delete_selected_card(self) -> None:
        row = self.cards_table.currentRow()
        if row < 0 or row >= len(self._cards):
            return
        self._ctx.flashcard_service.delete_flashcard(self._cards[row].id)
        self.refresh_cards()
