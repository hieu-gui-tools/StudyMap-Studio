"""Single Question & Bulk Paste Questions modal dialogs."""

from __future__ import annotations

from PySide6.QtWidgets import (
    QDialog,
    QFormLayout,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from study_map_studio.utils.text import parse_bulk_questions


class QuestionDialog(QDialog):
    def __init__(
        self,
        parent: QWidget | None = None,
        *,
        window_title: str = "Thêm câu hỏi",
        question_number: str = "",
        title: str = "",
        content: str = "",
        notes: str = "",
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle(window_title)
        self.setMinimumWidth(480)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 18, 20, 18)
        layout.setSpacing(12)

        form = QFormLayout()
        form.setSpacing(10)

        self.num_edit = QLineEdit(question_number)
        self.num_edit.setPlaceholderText("Để trống để tự đánh số (ví dụ: Câu 01)")
        form.addRow("Số thứ tự:", self.num_edit)

        self.title_edit = QLineEdit(title)
        self.title_edit.setPlaceholderText("Ví dụ: Trình bày cơ chế thông khí phổi.")
        form.addRow("Tiêu đề câu hỏi *:", self.title_edit)

        self.content_edit = QPlainTextEdit(content)
        self.content_edit.setPlaceholderText("Nội dung chi tiết hoặc yêu cầu của câu hỏi...")
        self.content_edit.setMaximumHeight(110)
        form.addRow("Nội dung:", self.content_edit)

        self.notes_edit = QPlainTextEdit(notes)
        self.notes_edit.setPlaceholderText("Ghi chú cá nhân...")
        self.notes_edit.setMaximumHeight(80)
        form.addRow("Ghi chú:", self.notes_edit)

        layout.addLayout(form)

        btns = QHBoxLayout()
        btns.addStretch(1)
        cancel_btn = QPushButton("Hủy")
        cancel_btn.clicked.connect(self.reject)
        save_btn = QPushButton("Lưu câu hỏi")
        save_btn.setObjectName("primaryBtn")
        save_btn.clicked.connect(self._on_accept)
        btns.addWidget(cancel_btn)
        btns.addWidget(save_btn)
        layout.addLayout(btns)

    def _on_accept(self) -> None:
        if not self.title_edit.text().strip():
            QMessageBox.warning(self, "Thiếu thông tin", "Vui lòng nhập tiêu đề câu hỏi.")
            self.title_edit.setFocus()
            return
        self.accept()

    def values(self) -> dict[str, str]:
        return {
            "question_number": self.num_edit.text().strip(),
            "title": self.title_edit.text().strip(),
            "content": self.content_edit.toPlainText().strip(),
            "notes": self.notes_edit.toPlainText().strip(),
        }


class BulkPasteQuestionsDialog(QDialog):
    """Paste 5–50+ questions from clipboard with live auto-number preview."""

    def __init__(self, parent: QWidget | None = None, start_index: int = 1) -> None:
        super().__init__(parent)
        self.setWindowTitle("Nhập danh sách câu hỏi hàng loạt")
        self.resize(760, 560)
        self._start_index = start_index

        layout = QVBoxLayout(self)
        layout.setContentsMargins(18, 16, 18, 16)
        layout.setSpacing(10)

        hint = QLabel(
            "Dán mỗi câu hỏi trên một dòng (hỗ trợ tự nhận diện 'Câu 01:', '1.', '1)', '- ...' hoặc văn bản thuần):"
        )
        hint.setWordWrap(True)
        layout.addWidget(hint)

        self.raw_edit = QPlainTextEdit()
        self.raw_edit.setPlaceholderText(
            "Câu 01: Trình bày cơ chế thông khí phổi.\n"
            "Câu 02: Trình bày cơ chế trao đổi khí.\n"
            "Câu 03: Trình bày cơ chế vận chuyển oxy trong máu."
        )
        self.raw_edit.textChanged.connect(self._refresh_preview)
        layout.addWidget(self.raw_edit, 2)

        self.preview_lbl = QLabel("Xem trước: 0 câu hỏi được nhận diện")
        layout.addWidget(self.preview_lbl)

        self.preview_table = QTableWidget(0, 2)
        self.preview_table.setHorizontalHeaderLabels(["Số thứ tự", "Nội dung câu hỏi"])
        self.preview_table.horizontalHeader().setSectionResizeMode(
            0, QHeaderView.ResizeMode.ResizeToContents
        )
        self.preview_table.horizontalHeader().setSectionResizeMode(
            1, QHeaderView.ResizeMode.Stretch
        )
        self.preview_table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        layout.addWidget(self.preview_table, 2)

        btns = QHBoxLayout()
        btns.addStretch(1)
        cancel_btn = QPushButton("Hủy")
        cancel_btn.clicked.connect(self.reject)
        self.import_btn = QPushButton("Thêm tất cả vào Bộ đề cương")
        self.import_btn.setObjectName("primaryBtn")
        self.import_btn.clicked.connect(self._on_accept)
        btns.addWidget(cancel_btn)
        btns.addWidget(self.import_btn)
        layout.addLayout(btns)

    def _refresh_preview(self) -> None:
        parsed = parse_bulk_questions(self.raw_edit.toPlainText(), start_index=self._start_index)
        self.preview_lbl.setText(f"Xem trước: {len(parsed)} câu hỏi được nhận diện")
        self.preview_table.setUpdatesEnabled(False)
        try:
            self.preview_table.setRowCount(len(parsed))
            for idx, item in enumerate(parsed):
                self.preview_table.setItem(idx, 0, QTableWidgetItem(item.question_number))
                self.preview_table.setItem(idx, 1, QTableWidgetItem(item.title))
        finally:
            self.preview_table.setUpdatesEnabled(True)

    def _on_accept(self) -> None:
        if not self.raw_edit.toPlainText().strip():
            QMessageBox.warning(self, "Chưa có dữ liệu", "Vui lòng dán ít nhất một câu hỏi.")
            return
        self.accept()

    def raw_text(self) -> str:
        return self.raw_edit.toPlainText()
