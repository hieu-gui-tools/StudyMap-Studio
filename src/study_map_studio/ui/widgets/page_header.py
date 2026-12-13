"""Reusable PageHeaderBar with breadcrumb, Ctrl+K Search trigger, and Quick Create menu."""

from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QMenu, QPushButton, QVBoxLayout, QWidget


class PageHeaderBar(QFrame):
    """Consistent top bar inside pages with breadcrumb, search, and quick actions."""

    search_requested = Signal()
    quick_create_subject = Signal()
    quick_create_outline = Signal()
    quick_create_mindmap = Signal()

    def __init__(
        self,
        title: str,
        subtitle: str = "",
        breadcrumb: str = "StudyMap Studio",
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.setObjectName("HeaderBar")

        root_layout = QHBoxLayout(self)
        root_layout.setContentsMargins(18, 12, 18, 12)
        root_layout.setSpacing(12)

        left_col = QVBoxLayout()
        left_col.setSpacing(2)

        self.breadcrumb_lbl = QLabel(breadcrumb)
        self.breadcrumb_lbl.setObjectName("mutedLabel")
        left_col.addWidget(self.breadcrumb_lbl)

        self.title_lbl = QLabel(title)
        self.title_lbl.setObjectName("pageTitle")
        left_col.addWidget(self.title_lbl)

        if subtitle:
            self.subtitle_lbl = QLabel(subtitle)
            self.subtitle_lbl.setObjectName("mutedLabel")
            left_col.addWidget(self.subtitle_lbl)
        else:
            self.subtitle_lbl = None

        root_layout.addLayout(left_col, 1)

        self.search_btn = QPushButton("🔍 Tìm kiếm nhanh (Ctrl+K)")
        self.search_btn.setToolTip("Tìm kiếm môn học, học phần, đề cương, câu hỏi và Mindmap (Ctrl+K)")
        self.search_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.search_btn.clicked.connect(self.search_requested.emit)
        root_layout.addWidget(self.search_btn)

        self.quick_btn = QPushButton("➕ Tạo nhanh")
        self.quick_btn.setObjectName("primaryBtn")
        self.quick_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        menu = QMenu(self.quick_btn)
        menu.addAction("📘 Môn học mới", self.quick_create_subject.emit)
        menu.addAction("📑 Bộ đề cương mới", self.quick_create_outline.emit)
        menu.addAction("🗺 Mindmap mới", self.quick_create_mindmap.emit)
        self.quick_btn.setMenu(menu)
        root_layout.addWidget(self.quick_btn)

    def set_breadcrumb(self, text: str) -> None:
        self.breadcrumb_lbl.setText(text)
