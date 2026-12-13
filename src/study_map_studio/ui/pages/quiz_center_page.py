"""Quiz Generator & Interactive Exam Runner Page (MCQ, True/False, Fill, Short, Matching, Essay)."""

from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QButtonGroup,
    QCheckBox,
    QComboBox,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QRadioButton,
    QScrollArea,
    QSpinBox,
    QSplitter,
    QVBoxLayout,
    QWidget,
)

from study_map_studio.learning.quiz_engine import QuizQuestionDTO, QuizSetDTO
from study_map_studio.ui.context import AppContext
from study_map_studio.ui.widgets.adaptive_button import AdaptivePushButton
from study_map_studio.ui.widgets.page_header import PageHeaderBar


def _clear_layout(layout) -> None:
    while layout.count():
        item = layout.takeAt(0)
        w = item.widget()
        if w is not None:
            w.hide()
            w.deleteLater()
        elif item.layout() is not None:
            _clear_layout(item.layout())


class QuizCenterPage(QWidget):
    """Generate quizzes from Mindmaps, take tests, auto-grade and inspect answers."""

    open_search_requested = Signal()

    def __init__(self, ctx: AppContext, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._ctx = ctx
        self.setObjectName("quizPage")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)

        self._quiz_sets: list[QuizSetDTO] = []
        self._active_quiz: QuizSetDTO | None = None
        self._answer_widgets: dict[str, object] = {}

        outer = QVBoxLayout(self)
        outer.setContentsMargins(18, 14, 18, 14)
        outer.setSpacing(12)

        self.header = PageHeaderBar(
            title="Trung Tâm Kiểm Tra && Đề Thi (Quiz Generator)",
            subtitle="Sinh bộ câu hỏi trắc nghiệm, Đúng/Sai, Điền khuyết, Ghép cặp và Tự luận từ Mindmap đã lưu.",
            breadcrumb="StudyMap Studio  ›  Kiểm tra",
        )
        self.header.search_requested.connect(self.open_search_requested.emit)
        outer.addWidget(self.header)

        splitter = QSplitter(Qt.Orientation.Horizontal)
        outer.addWidget(splitter, 1)

        # Left column: Generator + Saved Quiz Sets
        left_card = QFrame()
        left_card.setObjectName("SectionCard")
        l_lay = QVBoxLayout(left_card)
        l_lay.setContentsMargins(14, 12, 14, 12)
        l_lay.setSpacing(8)

        g_title = QLabel("⚡ Tạo đề kiểm tra mới")
        g_title.setObjectName("sectionTitle")
        l_lay.addWidget(g_title)

        self.quiz_title_edit = QLineEdit()
        self.quiz_title_edit.setPlaceholderText("Tên bộ đề (ví dụ: Kiểm tra Sinh lý hô hấp)")
        l_lay.addWidget(self.quiz_title_edit)

        self.mm_combo = QComboBox()
        l_lay.addWidget(self.mm_combo)

        types_row = QHBoxLayout()
        self.chk_mcq = QCheckBox("Trắc nghiệm")
        self.chk_mcq.setChecked(True)
        self.chk_tf = QCheckBox("Đúng/Sai")
        self.chk_tf.setChecked(True)
        self.chk_fill = QCheckBox("Điền khuyết")
        self.chk_fill.setChecked(True)
        types_row.addWidget(self.chk_mcq)
        types_row.addWidget(self.chk_tf)
        types_row.addWidget(self.chk_fill)
        l_lay.addLayout(types_row)

        types_row2 = QHBoxLayout()
        self.chk_short = QCheckBox("Trả lời ngắn")
        self.chk_short.setChecked(True)
        self.chk_match = QCheckBox("Ghép cặp")
        self.chk_essay = QCheckBox("Tự luận")
        types_row2.addWidget(self.chk_short)
        types_row2.addWidget(self.chk_match)
        types_row2.addWidget(self.chk_essay)
        l_lay.addLayout(types_row2)

        cnt_row = QHBoxLayout()
        cnt_row.addWidget(QLabel("Số câu:"))
        self.count_spin = QSpinBox()
        self.count_spin.setRange(1, 30)
        self.count_spin.setValue(8)
        cnt_row.addWidget(self.count_spin)
        gen_btn = AdaptivePushButton("⚡ Sinh đề ngay")
        gen_btn.setObjectName("primaryBtn")
        gen_btn.clicked.connect(self._generate_quiz)
        cnt_row.addWidget(gen_btn, 1)
        l_lay.addLayout(cnt_row)

        l_lay.addWidget(QLabel("📚 Bộ đề đã tạo:"))
        self.quiz_list = QListWidget()
        self.quiz_list.currentRowChanged.connect(self._on_quiz_selected)
        l_lay.addWidget(self.quiz_list, 1)

        del_btn = QPushButton("🗑 Xóa đề đang chọn")
        del_btn.setObjectName("dangerBtn")
        del_btn.clicked.connect(self._delete_quiz)
        l_lay.addWidget(del_btn)
        splitter.addWidget(left_card)

        # Right column: Quiz Runner + Grading Result
        right_card = QFrame()
        right_card.setObjectName("SectionCard")
        r_lay = QVBoxLayout(right_card)
        r_lay.setContentsMargins(16, 14, 16, 14)
        r_lay.setSpacing(10)

        self.quiz_header_lbl = QLabel("Chọn hoặc tạo một bộ đề kiểm tra để bắt đầu làm bài.")
        self.quiz_header_lbl.setObjectName("sectionTitle")
        r_lay.addWidget(self.quiz_header_lbl)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        self.q_container = QWidget()
        self.q_layout = QVBoxLayout(self.q_container)
        self.q_layout.setContentsMargins(0, 0, 6, 10)
        self.q_layout.setSpacing(12)
        scroll.setWidget(self.q_container)
        r_lay.addWidget(scroll, 1)

        self.result_lbl = QLabel("")
        self.result_lbl.setWordWrap(True)
        r_lay.addWidget(self.result_lbl)

        sub_row = QHBoxLayout()
        sub_row.addStretch(1)
        self.submit_btn = AdaptivePushButton("✅ Nộp bài && Chấm điểm")
        self.submit_btn.setObjectName("successBtn")
        self.submit_btn.setEnabled(False)
        self.submit_btn.clicked.connect(self._submit_quiz)
        sub_row.addWidget(self.submit_btn)
        r_lay.addLayout(sub_row)

        splitter.addWidget(right_card)
        splitter.setSizes([350, 650])

    def refresh_data(self) -> None:
        mms = self._ctx.mindmap_service.list_mindmaps(self._ctx.workspace_id)
        cur = self.mm_combo.currentData()
        self.mm_combo.blockSignals(True)
        try:
            self.mm_combo.clear()
            for m in mms:
                self.mm_combo.addItem(f"{m.title} ({m.node_count} nodes)", m.id)
            if cur:
                idx = self.mm_combo.findData(cur)
                if idx >= 0:
                    self.mm_combo.setCurrentIndex(idx)
        finally:
            self.mm_combo.blockSignals(False)

        self._quiz_sets = self._ctx.quiz_service.list_quiz_sets(self._ctx.workspace_id)
        self.quiz_list.blockSignals(True)
        try:
            self.quiz_list.clear()
            for qs in self._quiz_sets:
                it = QListWidgetItem(
                    f"📝 {qs.title}\n   {len(qs.questions)} câu • Lượt thi: {qs.attempts_count} • Cao nhất: {qs.best_score}%"
                )
                it.setData(Qt.ItemDataRole.UserRole, qs.id)
                self.quiz_list.addItem(it)
            if self._quiz_sets:
                self.quiz_list.setCurrentRow(0)
                self._active_quiz = self._quiz_sets[0]
            else:
                self._active_quiz = None
        finally:
            self.quiz_list.blockSignals(False)

        self._render_active_quiz()

    def _generate_quiz(self) -> None:
        mid = self.mm_combo.currentData()
        if not mid:
            QMessageBox.information(self, "Chưa có Mindmap", "Hãy tạo một Mindmap có node con trước.")
            return
        q_types: list[str] = []
        if self.chk_mcq.isChecked():
            q_types.append("mcq")
        if self.chk_tf.isChecked():
            q_types.append("true_false")
        if self.chk_fill.isChecked():
            q_types.append("fill_blank")
        if self.chk_short.isChecked():
            q_types.append("short_answer")
        if self.chk_match.isChecked():
            q_types.append("matching")
        if self.chk_essay.isChecked():
            q_types.append("essay")
        if not q_types:
            q_types = ["mcq", "true_false"]

        title = self.quiz_title_edit.text().strip() or f"Kiểm tra: {self.mm_combo.currentText()}"
        try:
            created = self._ctx.quiz_service.generate_from_mindmaps(
                self._ctx.workspace_id,
                [str(mid)],
                title=title,
                question_types=q_types,
                max_questions=int(self.count_spin.value()),
            )
        except Exception as exc:
            QMessageBox.warning(self, "Không thể tạo đề", str(exc))
            return

        self.refresh_data()
        for idx, qs in enumerate(self._quiz_sets):
            if qs.id == created.id:
                self.quiz_list.setCurrentRow(idx)
                break

    def _on_quiz_selected(self, row: int) -> None:
        if 0 <= row < len(self._quiz_sets):
            self._active_quiz = self._quiz_sets[row]
        else:
            self._active_quiz = None
        self._render_active_quiz()

    def _render_active_quiz(self) -> None:
        _clear_layout(self.q_layout)
        self._answer_widgets.clear()
        self.result_lbl.clear()

        if self._active_quiz is None:
            self.quiz_header_lbl.setText("Chưa có bộ đề kiểm tra nào được chọn.")
            self.submit_btn.setEnabled(False)
            return

        qs = self._active_quiz
        self.quiz_header_lbl.setText(f"📝 {qs.title} ({len(qs.questions)} câu)")
        self.submit_btn.setEnabled(bool(qs.questions))

        for idx, qq in enumerate(qs.questions, start=1):
            card = QFrame()
            card.setObjectName("SubCard")
            c_lay = QVBoxLayout(card)
            c_lay.setContentsMargins(14, 12, 14, 12)
            c_lay.setSpacing(6)

            lbl = QLabel(f"Câu {idx} [{qq.question_type.upper()}]: {qq.prompt}")
            lbl.setWordWrap(True)
            lbl.setStyleSheet("font-weight: 600;")
            c_lay.addWidget(lbl)

            if qq.question_type in ("mcq", "true_false") and qq.options:
                grp = QButtonGroup(card)
                for opt_lbl, _is_corr in qq.options:
                    rb = QRadioButton(opt_lbl)
                    grp.addButton(rb)
                    c_lay.addWidget(rb)
                self._answer_widgets[qq.id] = grp
            elif qq.question_type == "matching" and qq.pairs:
                rights = [r for _, r in qq.pairs]
                combos: list[tuple[str, QComboBox]] = []
                for left_term, _r in qq.pairs:
                    row_m = QHBoxLayout()
                    row_m.addWidget(QLabel(f"• {left_term}  ➜"))
                    cb = QComboBox()
                    for r_opt in rights:
                        cb.addItem(r_opt, r_opt)
                    row_m.addWidget(cb, 1)
                    c_lay.addLayout(row_m)
                    combos.append((left_term, cb))
                self._answer_widgets[qq.id] = combos
            elif qq.question_type == "essay":
                edit = QPlainTextEdit()
                edit.setMaximumHeight(85)
                edit.setPlaceholderText("Nhập câu trả lời tự luận của bạn...")
                c_lay.addWidget(edit)
                self._answer_widgets[qq.id] = edit
            else:
                edit = QLineEdit()
                edit.setPlaceholderText("Nhập đáp án của bạn...")
                c_lay.addWidget(edit)
                self._answer_widgets[qq.id] = edit

            self.q_layout.addWidget(card)
        self.q_layout.addStretch(1)

    def _collect_answers(self, questions: list[QuizQuestionDTO]) -> dict[str, str]:
        ans: dict[str, str] = {}
        for qq in questions:
            w = self._answer_widgets.get(qq.id)
            if isinstance(w, QButtonGroup):
                btn = w.checkedButton()
                ans[qq.id] = btn.text() if btn else ""
            elif isinstance(w, list):
                ans[qq.id] = "; ".join(f"{lt} -> {cb.currentText()}" for lt, cb in w)
            elif isinstance(w, QPlainTextEdit):
                ans[qq.id] = w.toPlainText().strip()
            elif isinstance(w, QLineEdit):
                ans[qq.id] = w.text().strip()
        return ans

    def _submit_quiz(self) -> None:
        if self._active_quiz is None:
            return
        answers = self._collect_answers(self._active_quiz.questions)
        res = self._ctx.quiz_service.submit_attempt(self._active_quiz.id, answers)
        lines = [
            f"🎯 Kết quả: {res.correct_count}/{res.total_questions} câu đúng — Điểm: {res.score}%"
        ]
        for idx, (_prompt, _ok, fb) in enumerate(res.details, start=1):
            lines.append(f"Câu {idx}: {fb}")
        self.result_lbl.setText("\n".join(lines))
        # Refresh list counts silently
        self._quiz_sets = self._ctx.quiz_service.list_quiz_sets(self._ctx.workspace_id)

    def _delete_quiz(self) -> None:
        if self._active_quiz is None:
            return
        self._ctx.quiz_service.delete_quiz_set(self._active_quiz.id)
        self.refresh_data()
