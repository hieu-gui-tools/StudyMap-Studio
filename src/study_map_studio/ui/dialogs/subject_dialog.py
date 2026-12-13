"""Create/Edit Subject modal dialog."""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from study_map_studio.core.constants import SUBJECT_COLORS, SUBJECT_ICONS


class SubjectDialog(QDialog):
    def __init__(
        self,
        parent: QWidget | None = None,
        *,
        title_window: str = "Môn học mới",
        name: str = "",
        code: str = "",
        description: str = "",
        icon: str = "📘",
        color: str = "#0B6E8C",
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle(title_window)
        self.setMinimumWidth(440)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 18, 20, 18)
        layout.setSpacing(12)

        form = QFormLayout()
        form.setSpacing(10)

        self.name_edit = QLineEdit(name)
        self.name_edit.setPlaceholderText("Ví dụ: Sinh lý học")
        form.addRow("Tên môn học *:", self.name_edit)

        self.code_edit = QLineEdit(code)
        self.code_edit.setPlaceholderText("Ví dụ: SLH-2026")
        form.addRow("Mã môn:", self.code_edit)

        self.icon_combo = QComboBox()
        for ic in SUBJECT_ICONS:
            self.icon_combo.addItem(f"{ic}", ic)
        idx_ic = self.icon_combo.findData(icon)
        if idx_ic >= 0:
            self.icon_combo.setCurrentIndex(idx_ic)
        form.addRow("Biểu tượng:", self.icon_combo)

        self.color_combo = QComboBox()
        for c in SUBJECT_COLORS:
            self.color_combo.addItem(f"● {c}", c)
        idx_col = self.color_combo.findData(color)
        if idx_col >= 0:
            self.color_combo.setCurrentIndex(idx_col)
        form.addRow("Màu nhận diện:", self.color_combo)

        self.desc_edit = QPlainTextEdit(description)
        self.desc_edit.setPlaceholderText("Mô tả ngắn về môn học hoặc mục tiêu ôn tập...")
        self.desc_edit.setMaximumHeight(90)
        form.addRow("Mô tả:", self.desc_edit)

        layout.addLayout(form)

        note = QLabel("Mẹo: Bạn có thể tạo học phần, chủ đề hoặc bộ đề cương trực tiếp trong môn học.")
        note.setWordWrap(True)
        layout.addWidget(note)

        btns = QHBoxLayout()
        btns.addStretch(1)
        cancel_btn = QPushButton("Hủy")
        cancel_btn.clicked.connect(self.reject)
        save_btn = QPushButton("Lưu môn học")
        save_btn.setObjectName("primaryBtn")
        save_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        save_btn.clicked.connect(self._on_accept)
        btns.addWidget(cancel_btn)
        btns.addWidget(save_btn)
        layout.addLayout(btns)

    def _on_accept(self) -> None:
        if not self.name_edit.text().strip():
            QMessageBox.warning(self, "Thiếu thông tin", "Vui lòng nhập tên môn học.")
            self.name_edit.setFocus()
            return
        self.accept()

    def values(self) -> dict[str, str]:
        return {
            "name": self.name_edit.text().strip(),
            "code": self.code_edit.text().strip(),
            "description": self.desc_edit.toPlainText().strip(),
            "icon": self.icon_combo.currentData() or "📘",
            "color": self.color_combo.currentData() or "#0B6E8C",
        }
