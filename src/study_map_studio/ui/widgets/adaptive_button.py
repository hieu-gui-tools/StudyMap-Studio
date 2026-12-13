"""Static multi-line AdaptivePushButton preserving full QSS bevel (no marquee animation)."""

from __future__ import annotations

from PySide6.QtCore import QRect, QSize, Qt
from PySide6.QtGui import QFont, QPainter, QPaintEvent, QPalette
from PySide6.QtWidgets import QPushButton, QStyle, QStyleOptionButton, QStylePainter, QWidget


class AdaptivePushButton(QPushButton):
    """QPushButton supporting static multi-line word-wrap, adaptive font scaling, and QSS bevels."""

    def __init__(self, text: str = "", parent: QWidget | None = None) -> None:
        super().__init__(text, parent)
        self.setMinimumHeight(36)

    def sizeHint(self) -> QSize:
        base = super().sizeHint()
        if "\n" in self.text() or len(self.text()) > 22:
            return QSize(max(120, base.width()), max(42, base.height()))
        return QSize(base.width(), max(36, base.height()))

    def paintEvent(self, event: QPaintEvent) -> None:
        style_painter = QStylePainter(self)
        opt = QStyleOptionButton()
        self.initStyleOption(opt)
        full_text = opt.text
        opt.text = ""
        style_painter.drawControl(QStyle.ControlElement.CE_PushButtonBevel, opt)
        style_painter.end()

        if not full_text:
            return

        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.TextAntialiasing, True)

        font = QFont(self.font())
        base_pt = font.pointSizeF() if font.pointSizeF() > 0 else 9.5
        if len(full_text) > 22 or self.width() < 130 or "\n" in full_text:
            font.setPointSizeF(max(8.0, base_pt - 1.0))
        painter.setFont(font)

        text_color = opt.palette.color(QPalette.ColorRole.ButtonText)
        painter.setPen(text_color)
        content_rect = QRect(8, 3, max(0, self.width() - 16), max(0, self.height() - 6))
        flags = int(Qt.AlignmentFlag.AlignCenter | Qt.TextFlag.TextWordWrap)
        painter.drawText(content_rect, flags, full_text)
        painter.end()
