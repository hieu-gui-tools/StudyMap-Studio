"""MindmapScene: reconciles layout engine output into QGraphicsItems and draws canvas pattern."""

from __future__ import annotations

from collections.abc import Callable

from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QBrush, QColor, QLinearGradient, QPainter, QPen
from PySide6.QtWidgets import QGraphicsScene

from study_map_studio.mindmap.edge_item import MindmapEdgeItem
from study_map_studio.mindmap.engine import MindmapDocumentController
from study_map_studio.mindmap.models import LayoutConfig, LayoutResult
from study_map_studio.mindmap.node_item import MindmapNodeItem, measure_node_with_qt
from study_map_studio.mindmap.themes import get_branch_color, get_mindmap_theme
from study_map_studio.mindmap.tree_layout import HorizontalTreeLayoutEngine


class MindmapScene(QGraphicsScene):
    """QGraphicsScene rendering Progressive Horizontal Tree Mindmap."""

    def __init__(self, controller: MindmapDocumentController, parent=None) -> None:
        super().__init__(parent)
        self.controller = controller
        self.layout_engine = HorizontalTreeLayoutEngine(LayoutConfig())
        self.node_items: dict[str, MindmapNodeItem] = {}
        self.edge_items: list[MindmapEdgeItem] = []
        self.last_layout: LayoutResult | None = None
        self.search_hits: set[str] = set()
        self.active_search_hit: str | None = None
        self.masked_node_ids: set[str] = set()
        self.transparent_background = False
        self.show_quick_add_button = False
        self.quick_add_max_depth = 0  # 0 = all depths allowed
        self._callbacks: dict[str, Callable] = {}

    def set_callbacks(self, callbacks: dict[str, Callable]) -> None:
        self._callbacks = callbacks

    def set_masked_nodes(self, masked_ids: set[str]) -> None:
        self.masked_node_ids = set(masked_ids)
        self.rebuild()

    def set_search_highlights(self, hits: list[str], active_id: str | None) -> None:
        self.search_hits = set(hits)
        self.active_search_hit = active_id
        self.rebuild()

    def rebuild(self) -> LayoutResult:
        """Recompute layout and synchronize scene items cleanly."""
        self.clear()
        self.node_items.clear()
        self.edge_items.clear()

        if not self.controller.root_id or self.controller.root_id not in self.controller.nodes:
            self.last_layout = None
            return LayoutResult({}, [], [], {}, {}, (0.0, 0.0, 0.0, 0.0))

        vis_opts = self.controller.view_state.visual
        layout = self.layout_engine.compute(
            self.controller.nodes,
            self.controller.root_id,
            self.controller.view_state,
            size_measurer=lambda nd, cc, ir, ie, cfg: measure_node_with_qt(
                nd, cc, ir, ie, cfg, font_family=vis_opts.font_family
            ),
        )
        self.last_layout = layout
        self.controller.last_layout_boxes = dict(layout.boxes)

        theme = get_mindmap_theme(self.controller.view_state.theme_id)
        d1_map = self.controller.depth_1_index_map()
        selected_id = self.controller.view_state.selected_node_id
        path_ids = self.controller.ancestor_path(selected_id)

        # Draw edges first (below node cards)
        for parent_id, child_id in layout.edges:
            p_box = layout.boxes[parent_id]
            c_box = layout.boxes[child_id]
            b_color = get_branch_color(
                child_id,
                self.controller.nodes,
                self.controller.root_id,
                theme,
                d1_map,
            )
            highlighted = parent_id in path_ids and child_id in path_ids
            edge = MindmapEdgeItem(
                p_box,
                c_box,
                connector_style=self.controller.view_state.connector_style,
                color=b_color,
                highlighted=highlighted,
                parent_has_toggle=layout.child_counts.get(parent_id, 0) > 0,
                line_width=vis_opts.connector_width,
            )
            self.addItem(edge)
            self.edge_items.append(edge)

        # Draw node cards
        for nid in layout.visible_ids:
            nd = self.controller.nodes[nid]
            box = layout.boxes[nid]
            c_cnt = layout.child_counts.get(nid, 0)
            is_exp = nid in self.controller.view_state.expanded_ids and c_cnt > 0
            b_color = get_branch_color(
                nid,
                self.controller.nodes,
                self.controller.root_id,
                theme,
                d1_map,
            )
            can_quick_add = self.show_quick_add_button and (
                self.quick_add_max_depth <= 0 or nd.depth < self.quick_add_max_depth
            )
            item = MindmapNodeItem(
                nd,
                width=box.width,
                height=box.height,
                child_count=c_cnt,
                is_root=(nid == self.controller.root_id),
                is_expanded=is_exp,
                is_selected=(nid == selected_id),
                is_on_path=(nid in path_ids),
                is_search_hit=(nid in self.search_hits),
                is_active_search_hit=(nid == self.active_search_hit),
                theme=theme,
                branch_color=b_color,
                callbacks=self._callbacks,
                visual=vis_opts,
                is_masked=(nid in self.masked_node_ids),
                show_quick_add=can_quick_add,
            )
            item.setPos(box.x, box.y)
            self.addItem(item)
            self.node_items[nid] = item

        min_x, min_y, max_x, max_y = layout.bounds
        pad = 650.0
        self.setSceneRect(
            QRectF(
                min_x - pad,
                min_y - pad,
                (max_x - min_x) + pad * 2,
                (max_y - min_y) + pad * 2,
            )
        )
        self.update()
        return layout

    def drawBackground(self, painter: QPainter, rect: QRectF) -> None:
        if self.transparent_background:
            return
        theme = get_mindmap_theme(self.controller.view_state.theme_id)
        vis_opts = self.controller.view_state.visual
        bg_style = vis_opts.bg_style
        if bg_style == "transparent":
            return
        if bg_style == "paper":
            painter.fillRect(rect, QBrush(QColor("#FAF7F0")))
        elif bg_style == "gradient":
            grad = QLinearGradient(rect.topLeft(), rect.bottomRight())
            base = QColor(theme.canvas_bg)
            grad.setColorAt(0.0, base)
            grad.setColorAt(1.0, base.darker(106) if not theme.is_dark else base.lighter(115))
            painter.fillRect(rect, grad)
        else:
            painter.fillRect(rect, QBrush(QColor(theme.canvas_bg)))

        pattern = theme.canvas_pattern if bg_style == "theme" else bg_style
        if pattern in ("solid", "gradient", "paper"):
            return

        step = 28
        left = int(rect.left()) - (int(rect.left()) % step)
        top = int(rect.top()) - (int(rect.top()) % step)

        if pattern == "grid":
            painter.setPen(QPen(QColor(theme.pattern_color), 0.7))
            x = left
            while x <= rect.right():
                painter.drawLine(x, int(rect.top()), x, int(rect.bottom()))
                x += step
            y = top
            while y <= rect.bottom():
                painter.drawLine(int(rect.left()), y, int(rect.right()), y)
                y += step
        elif pattern == "dots":
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(theme.pattern_color))
            y = top
            while y <= rect.bottom():
                x = left
                while x <= rect.right():
                    painter.drawEllipse(x - 1, y - 1, 2, 2)
                    x += step
                y += step
