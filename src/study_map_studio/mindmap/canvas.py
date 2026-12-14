"""MindmapCanvasView with cursor-anchored zoom, pan, keyboard shortcuts, and MiniMap."""

from __future__ import annotations

from PySide6.QtCore import QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QKeyEvent, QMouseEvent, QPainter, QPen, QWheelEvent
from PySide6.QtWidgets import QGraphicsView, QWidget

from study_map_studio.mindmap.scene import MindmapScene
from study_map_studio.mindmap.themes import get_mindmap_theme


class MiniMapOverlay(QWidget):
    """Interactive corner mini-map showing full tree bounds and current viewport rectangle."""

    def __init__(self, canvas: MindmapCanvasView) -> None:
        super().__init__(canvas)
        self._canvas = canvas
        self.setFixedSize(196, 132)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self._dragging = False

    def paintEvent(self, event) -> None:
        scene = self._canvas.mindmap_scene
        layout = scene.last_layout
        if layout is None or not layout.boxes:
            return

        theme = get_mindmap_theme(scene.controller.view_state.theme_id)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)

        bg = QColor("#1E242E" if theme.is_dark else "#FFFFFF")
        bg.setAlpha(225)
        border = QColor("#334155" if theme.is_dark else "#CBD5E1")
        painter.setPen(QPen(border, 1.2))
        painter.setBrush(bg)
        painter.drawRoundedRect(self.rect().adjusted(1, 1, -1, -1), 8, 8)

        min_x, min_y, max_x, max_y = layout.bounds
        pad = 60.0
        world = QRectF(
            min_x - pad,
            min_y - pad,
            max(200.0, (max_x - min_x) + pad * 2),
            max(140.0, (max_y - min_y) + pad * 2),
        )
        inner = self.rect().adjusted(8, 8, -8, -8)
        scale = min(inner.width() / world.width(), inner.height() / world.height())
        ox = inner.x() + (inner.width() - world.width() * scale) / 2.0
        oy = inner.y() + (inner.height() - world.height() * scale) / 2.0

        def map_rect(r: QRectF) -> QRectF:
            return QRectF(
                ox + (r.x() - world.x()) * scale,
                oy + (r.y() - world.y()) * scale,
                max(3.0, r.width() * scale),
                max(2.0, r.height() * scale),
            )

        selected_id = scene.controller.view_state.selected_node_id
        for nid, box in layout.boxes.items():
            mr = map_rect(QRectF(box.x, box.y, box.width, box.height))
            if nid == scene.controller.root_id:
                painter.setBrush(QColor(theme.root_bg))
            elif nid == selected_id:
                painter.setBrush(QColor(theme.selected_ring))
            else:
                painter.setBrush(QColor(theme.branch_palette[0]))
            painter.setPen(Qt.PenStyle.NoPen)
            painter.drawRoundedRect(mr, 1.5, 1.5)

        # Draw viewport box
        vp_poly = self._canvas.mapToScene(self._canvas.viewport().rect())
        vp_rect = map_rect(vp_poly.boundingRect()).intersected(QRectF(inner))
        accent = QColor(theme.selected_ring)
        fill = QColor(accent)
        fill.setAlpha(36)
        painter.setPen(QPen(accent, 1.4))
        painter.setBrush(fill)
        painter.drawRect(vp_rect)

    def _jump_to(self, pos: QPointF) -> None:
        layout = self._canvas.mindmap_scene.last_layout
        if layout is None or not layout.boxes:
            return
        min_x, min_y, max_x, max_y = layout.bounds
        pad = 60.0
        world = QRectF(
            min_x - pad,
            min_y - pad,
            max(200.0, (max_x - min_x) + pad * 2),
            max(140.0, (max_y - min_y) + pad * 2),
        )
        inner = self.rect().adjusted(8, 8, -8, -8)
        scale = min(inner.width() / world.width(), inner.height() / world.height())
        ox = inner.x() + (inner.width() - world.width() * scale) / 2.0
        oy = inner.y() + (inner.height() - world.height() * scale) / 2.0
        sx = world.x() + (pos.x() - ox) / max(1e-6, scale)
        sy = world.y() + (pos.y() - oy) / max(1e-6, scale)
        self._canvas.centerOn(sx, sy)
        self.update()

    def mousePressEvent(self, event: QMouseEvent) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self._dragging = True
            self._jump_to(event.position())

    def mouseMoveEvent(self, event: QMouseEvent) -> None:
        if self._dragging:
            self._jump_to(event.position())

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:
        self._dragging = False


class MindmapCanvasView(QGraphicsView):
    """High-FPS Mindmap canvas with zoom, pan, keyboard shortcuts, and mini-map."""

    zoom_changed = Signal(float)
    action_requested = Signal(str)  # shortcut semantic actions

    MIN_ZOOM = 0.22
    MAX_ZOOM = 2.40

    def __init__(self, scene: MindmapScene, parent=None) -> None:
        super().__init__(scene, parent)
        self.mindmap_scene = scene
        self._zoom = 1.0
        self._panning = False
        self._pan_start = QPointF()
        self._space_held = False

        self.setRenderHints(
            QPainter.RenderHint.Antialiasing
            | QPainter.RenderHint.TextAntialiasing
            | QPainter.RenderHint.SmoothPixmapTransform
        )
        self.setViewportUpdateMode(QGraphicsView.ViewportUpdateMode.BoundingRectViewportUpdate)
        self.setTransformationAnchor(QGraphicsView.ViewportAnchor.AnchorUnderMouse)
        self.setResizeAnchor(QGraphicsView.ViewportAnchor.AnchorViewCenter)
        self.setDragMode(QGraphicsView.DragMode.NoDrag)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)

        self.minimap = MiniMapOverlay(self)
        self.minimap.show()
        self.horizontalScrollBar().valueChanged.connect(lambda _v: self.minimap.update())
        self.verticalScrollBar().valueChanged.connect(lambda _v: self.minimap.update())

    @property
    def zoom_level(self) -> float:
        return self._zoom

    def set_minimap_visible(self, visible: bool) -> None:
        self.minimap.setVisible(visible)

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        margin = 16
        self.minimap.move(
            max(margin, self.width() - self.minimap.width() - margin),
            max(margin, self.height() - self.minimap.height() - margin),
        )

    def apply_zoom(self, factor_target: float) -> None:
        clamped = max(self.MIN_ZOOM, min(self.MAX_ZOOM, float(factor_target)))
        actual_scale = max(1e-4, float(self.transform().m11()))
        if abs(clamped - actual_scale) < 1e-4:
            self._zoom = actual_scale
            return
        scale_ratio = clamped / actual_scale
        self.scale(scale_ratio, scale_ratio)
        self._zoom = float(self.transform().m11())
        self.mindmap_scene.controller.view_state.zoom_level = round(self._zoom, 3)
        self.zoom_changed.emit(self._zoom)
        self.minimap.update()

    def zoom_in(self) -> None:
        actual = max(self.MIN_ZOOM, min(self.MAX_ZOOM, float(self.transform().m11())))
        self.apply_zoom(actual * 1.22)

    def zoom_out(self) -> None:
        actual = max(self.MIN_ZOOM, min(self.MAX_ZOOM, float(self.transform().m11())))
        self.apply_zoom(actual / 1.22)

    def reset_view(self) -> None:
        self.resetTransform()
        self._zoom = 1.0
        self.mindmap_scene.controller.view_state.zoom_level = 1.0
        self.zoom_changed.emit(1.0)
        self.center_root()
        self.minimap.update()

    def center_root(self) -> None:
        root_id = self.mindmap_scene.controller.root_id
        item = self.mindmap_scene.node_items.get(root_id)
        if item is not None:
            self.centerOn(item)
            self.minimap.update()

    def center_on_node(self, node_id: str) -> None:
        item = self.mindmap_scene.node_items.get(node_id)
        if item is not None:
            self.ensureVisible(item, 80, 60)
            self.centerOn(item)
            self.minimap.update()

    def fit_to_screen(self) -> None:
        layout = self.mindmap_scene.last_layout
        if layout is None or not layout.boxes:
            return
        vp = self.viewport()
        if vp is None or vp.width() < 40 or vp.height() < 40:
            return
        min_x, min_y, max_x, max_y = layout.bounds
        content_rect = QRectF(min_x, min_y, max(120.0, max_x - min_x), max(80.0, max_y - min_y))
        padded = content_rect.adjusted(-48, -48, 48, 48)
        self.fitInView(padded, Qt.AspectRatioMode.KeepAspectRatio)
        current_scale = float(self.transform().m11())
        if current_scale > 1.15:
            self.resetTransform()
            self._zoom = 1.0
            self.centerOn(padded.center())
        elif current_scale < self.MIN_ZOOM:
            self.apply_zoom(self.MIN_ZOOM)
            self.centerOn(padded.center())
        else:
            self._zoom = current_scale
        self.mindmap_scene.controller.view_state.zoom_level = round(self._zoom, 3)
        self.zoom_changed.emit(self._zoom)
        self.minimap.update()

    def wheelEvent(self, event: QWheelEvent) -> None:
        angle_y = event.angleDelta().y()
        pixel_y = event.pixelDelta().y()
        delta = angle_y if angle_y != 0 else pixel_y
        if delta != 0:
            steps = max(-2.5, min(2.5, delta / 120.0))
            actual = max(self.MIN_ZOOM, min(self.MAX_ZOOM, float(self.transform().m11())))
            self.apply_zoom(actual * (1.15**steps))
            event.accept()
            return
        super().wheelEvent(event)

    def mousePressEvent(self, event: QMouseEvent) -> None:
        if event.button() == Qt.MouseButton.MiddleButton or (
            event.button() == Qt.MouseButton.LeftButton
            and (self._space_held or self.itemAt(event.pos()) is None)
        ):
            self._panning = True
            self._pan_start = event.position()
            self.setCursor(Qt.CursorShape.ClosedHandCursor)
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event: QMouseEvent) -> None:
        if self._panning:
            delta = event.position() - self._pan_start
            self._pan_start = event.position()
            self.horizontalScrollBar().setValue(
                self.horizontalScrollBar().value() - int(delta.x())
            )
            self.verticalScrollBar().setValue(
                self.verticalScrollBar().value() - int(delta.y())
            )
            self.minimap.update()
            event.accept()
            return
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:
        if self._panning:
            self._panning = False
            self.setCursor(
                Qt.CursorShape.OpenHandCursor if self._space_held else Qt.CursorShape.ArrowCursor
            )
            event.accept()
            return
        super().mouseReleaseEvent(event)

    def keyPressEvent(self, event: QKeyEvent) -> None:
        key = event.key()
        mods = event.modifiers()
        ctrl = bool(mods & Qt.KeyboardModifier.ControlModifier)

        if key == Qt.Key.Key_Space and not event.isAutoRepeat():
            selected = self.mindmap_scene.controller.view_state.selected_node_id
            if selected and self.mindmap_scene.controller.child_count(selected) > 0:
                self.mindmap_scene.controller.toggle_expand(selected)
                event.accept()
                return
            self._space_held = True
            self.setCursor(Qt.CursorShape.OpenHandCursor)
        elif key == Qt.Key.Tab:
            self.action_requested.emit("add_child")
            event.accept()
            return
        elif key in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            self.action_requested.emit("add_sibling")
            event.accept()
            return
        elif key == Qt.Key.Key_Delete:
            self.action_requested.emit("delete_node")
            event.accept()
            return
        elif ctrl and key == Qt.Key.Key_C:
            self.action_requested.emit("copy_node")
            event.accept()
            return
        elif ctrl and key == Qt.Key.Key_V:
            self.action_requested.emit("paste_node")
            event.accept()
            return
        elif ctrl and key == Qt.Key.Key_Z:
            self.action_requested.emit("undo")
            event.accept()
            return
        elif ctrl and key == Qt.Key.Key_Y:
            self.action_requested.emit("redo")
            event.accept()
            return
        elif ctrl and key == Qt.Key.Key_F:
            self.action_requested.emit("find")
            event.accept()
            return
        elif ctrl and key == Qt.Key.Key_S:
            self.action_requested.emit("save")
            event.accept()
            return
        elif ctrl and key in (Qt.Key.Key_Plus, Qt.Key.Key_Equal):
            self.zoom_in()
            event.accept()
            return
        elif ctrl and key == Qt.Key.Key_Minus:
            self.zoom_out()
            event.accept()
            return
        elif ctrl and key == Qt.Key.Key_0:
            self.fit_to_screen()
            event.accept()
            return
        elif key in (Qt.Key.Key_Left, Qt.Key.Key_Right, Qt.Key.Key_Up, Qt.Key.Key_Down):
            self._navigate_arrow(key)
            event.accept()
            return
        super().keyPressEvent(event)

    def keyReleaseEvent(self, event: QKeyEvent) -> None:
        if event.key() == Qt.Key.Key_Space and not event.isAutoRepeat():
            self._space_held = False
            if not self._panning:
                self.setCursor(Qt.CursorShape.ArrowCursor)
        super().keyReleaseEvent(event)

    def _navigate_arrow(self, key: int) -> None:
        ctrl = self.mindmap_scene.controller
        sel = ctrl.view_state.selected_node_id or ctrl.root_id
        if sel not in ctrl.nodes:
            return
        nd = ctrl.nodes[sel]
        if key == Qt.Key.Key_Left and nd.parent_id:
            ctrl.select_node(nd.parent_id)
            self.center_on_node(nd.parent_id)
        elif key == Qt.Key.Key_Right:
            children = ctrl.children_of(sel)
            if children:
                if sel not in ctrl.view_state.expanded_ids:
                    ctrl.toggle_expand(sel)
                ctrl.select_node(children[0].id)
                self.center_on_node(children[0].id)
        elif key in (Qt.Key.Key_Up, Qt.Key.Key_Down) and nd.parent_id:
            siblings = ctrl.children_of(nd.parent_id)
            ids = [s.id for s in siblings]
            if sel in ids:
                idx = ids.index(sel)
                nxt = idx - 1 if key == Qt.Key.Key_Up else idx + 1
                if 0 <= nxt < len(ids):
                    ctrl.select_node(ids[nxt])
                    self.center_on_node(ids[nxt])
