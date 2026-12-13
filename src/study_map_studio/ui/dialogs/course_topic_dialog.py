"""Create/Edit Course or Topic modal dialog."""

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


class CourseOrTopicDialog(QDialog):
    def __init__(
        self,
        parent: QWidget | None = None,
        *,
        window_title: str = "Thêm mới",
        name: str = "",
        description: str = "",
        courses: list[tuple[str, str]] | None = None,
        selected_course_id: str | None = None,
        show_course_selector: bool = False,
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle(window_title)
        self.setMinimumWidth(420)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 18, 20, 18)
        layout.setSpacing(12)

        form = QFormLayout()
        form.setSpacing(10)

        self.name_edit = QLineEdit(name)
        self.name_edit.setPlaceholderText("Nhập tên...")
        form.addRow("Tên *:", self.name_edit)

        self.course_combo: QComboBox | None = None
        if show_course_selector:
            self.course_combo = QComboBox()
            self.course_combo.addItem("(Trực thuộc Môn học — không qua Học phần)", None)
            for cid, cname in courses or []:
                self.course_combo.addItem(cname, cid)
            if selected_course_id:
                idx = self.course_combo.findData(selected_course_id)
                if idx >= 0:
                    self.course_combo.setCurrentIndex(idx)
            form.addRow("Thuộc Học phần:", self.course_combo)

        self.desc_edit = QPlainTextEdit(description)
        self.desc_edit.setMaximumHeight(95)
        self.desc_edit.setPlaceholderText("Mô tả ngắn (không bắt buộc)...")
        form.addRow("Mô tả:", self.desc_edit)

        layout.addLayout(form)

        btns = QHBoxLayout()
        btns.addStretch(1)
        cancel_btn = QPushButton("Hủy")
        cancel_btn.clicked.connect(self.reject)
        ok_btn = QPushButton("Lưu")
        ok_btn.setObjectName("primaryBtn")
        ok_btn.clicked.connect(self._on_accept)
        btns.addWidget(cancel_btn)
        btns.addWidget(ok_btn)
        layout.addLayout(btns)

    def _on_accept(self) -> None:
        if not self.name_edit.text().strip():
            QMessageBox.warning(self, "Thiếu thông tin", "Vui lòng nhập tên.")
            self.name_edit.setFocus()
            return
        self.accept()

    def values(self) -> dict:
        return {
            "name": self.name_edit.text().strip(),
            "description": self.desc_edit.toPlainText().strip(),
            "course_id": self.course_combo.currentData() if self.course_combo else None,
        }
