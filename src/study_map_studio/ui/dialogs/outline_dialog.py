"""Create/Edit Outline Set modal dialog."""

from __future__ import annotations

from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QFormLayout,
    QHBoxLayout,
    QLineEdit,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QVBoxLayout,
    QWidget,
)


class OutlineDialog(QDialog):
    def __init__(
        self,
        parent: QWidget | None = None,
        *,
        window_title: str = "Bộ đề cương mới",
        subjects: list[tuple[str, str]] | None = None,
        selected_subject_id: str | None = None,
        title: str = "",
        description: str = "",
        allow_subject_change: bool = True,
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle(window_title)
        self.setMinimumWidth(440)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 18, 20, 18)
        layout.setSpacing(12)

        form = QFormLayout()
        form.setSpacing(10)

        self.subject_combo = QComboBox()
        for sid, sname in subjects or []:
            self.subject_combo.addItem(sname, sid)
        if selected_subject_id:
            idx = self.subject_combo.findData(selected_subject_id)
            if idx >= 0:
                self.subject_combo.setCurrentIndex(idx)
        self.subject_combo.setEnabled(allow_subject_change)
        form.addRow("Môn học *:", self.subject_combo)

        self.title_edit = QLineEdit(title)
        self.title_edit.setPlaceholderText("Ví dụ: Đề cương ôn tập cuối kỳ")
        form.addRow("Tên bộ đề cương *:", self.title_edit)

        self.desc_edit = QPlainTextEdit(description)
        self.desc_edit.setMaximumHeight(95)
        self.desc_edit.setPlaceholderText("Ghi chú phạm vi ôn tập...")
        form.addRow("Mô tả:", self.desc_edit)

        layout.addLayout(form)

        btns = QHBoxLayout()
        btns.addStretch(1)
        cancel_btn = QPushButton("Hủy")
        cancel_btn.clicked.connect(self.reject)
        save_btn = QPushButton("Lưu bộ đề cương")
        save_btn.setObjectName("primaryBtn")
        save_btn.clicked.connect(self._on_accept)
        btns.addWidget(cancel_btn)
        btns.addWidget(save_btn)
        layout.addLayout(btns)

    def _on_accept(self) -> None:
        if not self.subject_combo.currentData():
            QMessageBox.warning(self, "Thiếu môn học", "Hãy tạo hoặc chọn một môn học trước.")
            return
        if not self.title_edit.text().strip():
            QMessageBox.warning(self, "Thiếu thông tin", "Vui lòng nhập tên bộ đề cương.")
            self.title_edit.setFocus()
            return
        self.accept()

    def values(self) -> dict[str, str]:
        return {
            "subject_id": str(self.subject_combo.currentData() or ""),
            "title": self.title_edit.text().strip(),
            "description": self.desc_edit.toPlainText().strip(),
        }
