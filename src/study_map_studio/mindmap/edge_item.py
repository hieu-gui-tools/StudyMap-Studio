"""Bezier and Orthogonal Mindmap connector edge items."""

from __future__ import annotations

from PySide6.QtCore import QPointF, Qt
from PySide6.QtGui import QColor, QPainterPath, QPen
from PySide6.QtWidgets import QGraphicsPathItem

from study_map_studio.mindmap.models import NodeBox


class MindmapEdgeItem(QGraphicsPathItem):
    """Smooth Bezier or rounded Orthogonal connector from parent right toggle to child left edge."""

    def __init__(
        self,
        parent_box: NodeBox,
        child_box: NodeBox,
        *,
        connector_style: str,
        color: QColor,
        highlighted: bool = False,
        parent_has_toggle: bool = True,
        line_width: float = 2.0,
    ) -> None:
        super().__init__()
        self.setZValue(2.0 if highlighted else 1.0)

        start_x = parent_box.right + (11.0 if parent_has_toggle else 0.0)
        start_y = parent_box.center_y
        end_x = child_box.x
        end_y = child_box.center_y

        path = QPainterPath(QPointF(start_x, start_y))
        if connector_style == "orthogonal":
            mid_x = (start_x + end_x) / 2.0
            dy = end_y - start_y
            r = min(10.0, abs(dy) / 2.0, abs(end_x - start_x) / 4.0)
            if abs(dy) < 2.0 or r < 1.5:
                path.lineTo(mid_x, start_y)
                path.lineTo(mid_x, end_y)
                path.lineTo(end_x, end_y)
            else:
                sign = 1.0 if dy > 0 else -1.0
                path.lineTo(mid_x - r, start_y)
                path.quadTo(mid_x, start_y, mid_x, start_y + sign * r)
                path.lineTo(mid_x, end_y - sign * r)
                path.quadTo(mid_x, end_y, mid_x + r, end_y)
                path.lineTo(end_x, end_y)
        else:
            dx = max(32.0, (end_x - start_x) * 0.52)
            path.cubicTo(
                QPointF(start_x + dx, start_y),
                QPointF(end_x - dx, end_y),
                QPointF(end_x, end_y),
            )

        self.setPath(path)
        pen_color = QColor(color)
        pen_color.setAlpha(245 if highlighted else 185)
        pen = QPen(pen_color, (line_width + 1.0) if highlighted else line_width)
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
        self.setPen(pen)
