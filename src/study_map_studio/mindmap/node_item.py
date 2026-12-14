"""Custom QGraphicsObject node card for Progressive Horizontal Mindmap."""

from __future__ import annotations

from collections.abc import Callable

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QBrush, QColor, QFont, QFontMetricsF, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import (
    QGraphicsItem,
    QGraphicsObject,
    QMenu,
    QStyleOptionGraphicsItem,
    QWidget,
)

from study_map_studio.mindmap.models import LayoutConfig, MindmapVisualOptions, NodeData
from study_map_studio.mindmap.themes import MindmapTheme


def measure_node_with_qt(
    node: NodeData,
    child_count: int,
    is_root: bool,
    is_expanded: bool,
    cfg: LayoutConfig,
    font_family: str = "Segoe UI",
) -> tuple[float, float]:
    """Measure exact wrapped node card dimensions using QFontMetricsF."""
    min_w = cfg.root_min_width if is_root else cfg.min_node_width
    max_w = cfg.root_max_width if is_root else cfg.max_node_width

    title_font = QFont(font_family, 11 if is_root else 10, QFont.Weight.DemiBold)
    title_fm = QFontMetricsF(title_font)
    title_text = f"{node.icon} {node.title}".strip() if node.icon else node.title

    raw_title_w = title_fm.horizontalAdvance(title_text)
    extra_right = 34.0 if child_count > 0 else 10.0
    width = max(min_w, min(max_w, raw_title_w + cfg.padding_x * 2 + extra_right))

    inner_w = max(90.0, width - cfg.padding_x * 2 - (22.0 if child_count > 0 else 0.0))
    flags = int(Qt.TextFlag.TextWordWrap | Qt.AlignmentFlag.AlignLeft)
    title_rect = title_fm.boundingRect(QRectF(0, 0, inner_w, 400.0), flags, title_text)

    height = cfg.padding_y * 2 + max(20.0, title_rect.height())

    show_summary = bool(node.summary.strip()) and (is_expanded or child_count == 0 or is_root)
    if show_summary:
        sum_font = QFont("Segoe UI", 9)
        sum_fm = QFontMetricsF(sum_font)
        sum_rect = sum_fm.boundingRect(
            QRectF(0, 0, inner_w, sum_fm.lineSpacing() * 4.2), flags, node.summary.strip()
        )
        max_sum_h = sum_fm.lineSpacing() * 4.0 + 2.0
        height += 6.0 + min(max_sum_h, sum_rect.height())

    if child_count > 0:
        height += 22.0
    elif node.is_bookmarked:
        height += 6.0

    min_h = 68.0 if is_root else 48.0
    return round(width, 1), round(max(min_h, height), 1)


class MindmapNodeItem(QGraphicsObject):
    """Interactive rounded-card node with child badge and progressive [+]/[-] toggle."""

    TOGGLE_RADIUS = 10.0
    ADD_RADIUS = 10.5

    def __init__(
        self,
        node_data: NodeData,
        *,
        width: float,
        height: float,
        child_count: int,
        is_root: bool,
        is_expanded: bool,
        is_selected: bool,
        is_on_path: bool,
        is_search_hit: bool,
        is_active_search_hit: bool,
        theme: MindmapTheme,
        branch_color: QColor,
        callbacks: dict[str, Callable],
        visual: MindmapVisualOptions | None = None,
        is_masked: bool = False,
        show_quick_add: bool = False,
    ) -> None:
        super().__init__()
        self.node_id = node_data.id
        self.node_data = node_data
        self.card_width = width
        self.card_height = height
        self.child_count = child_count
        self.is_root = is_root
        self.is_expanded = is_expanded
        self.is_selected = is_selected
        self.is_on_path = is_on_path
        self.is_search_hit = is_search_hit
        self.is_active_search_hit = is_active_search_hit
        self.theme = theme
        self.branch_color = branch_color
        self._callbacks = callbacks
        self.visual = visual or MindmapVisualOptions()
        self.is_masked = is_masked
        self.show_quick_add = show_quick_add
        self._hovered = False
        self._toggle_hovered = False
        self._add_hovered = False
        self._drag_origin: QPointF | None = None
        self._was_dragged = False

        self.setAcceptHoverEvents(True)
        self.setFlag(QGraphicsItem.GraphicsItemFlag.ItemIsSelectable, False)
        self.setFlag(QGraphicsItem.GraphicsItemFlag.ItemIsMovable, True)
        self.setFlag(QGraphicsItem.GraphicsItemFlag.ItemSendsGeometryChanges, True)
        self.setZValue(10.0 if is_selected else (6.0 if is_root else 3.0))

    def toggle_rect(self) -> QRectF:
        r = self.TOGGLE_RADIUS
        cx = self.card_width
        cy = self.card_height / 2.0
        return QRectF(cx - r, cy - r, r * 2, r * 2)

    def quick_add_rect(self) -> QRectF:
        """Position the inline '+' quick-add button cleanly without overlapping collapse toggle."""
        r = self.ADD_RADIUS
        cx = self.card_width
        cy = 10.5 if self.child_count > 0 else (self.card_height / 2.0)
        return QRectF(cx - r, cy - r, r * 2, r * 2)

    def boundingRect(self) -> QRectF:
        pad_r = (
            max(self.TOGGLE_RADIUS, self.ADD_RADIUS) + 8.0
            if (self.child_count > 0 or self.show_quick_add)
            else 6.0
        )
        return QRectF(-6.0, -8.0, self.card_width + pad_r + 6.0, self.card_height + 16.0)

    def paint(
        self,
        painter: QPainter,
        option: QStyleOptionGraphicsItem,
        widget: QWidget | None = None,
    ) -> None:
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        painter.setRenderHint(QPainter.RenderHint.TextAntialiasing, True)

        rect = QRectF(0.0, 0.0, self.card_width, self.card_height)
        base_rad = float(self.visual.border_radius)
        radius = (base_rad + 2.0) if self.is_root else base_rad
        n_style = self.visual.node_style

        # Subtle multi-layer soft shadow (skip on minimal/outline_card)
        if n_style not in ("minimal", "outline_card"):
            shadow_alpha = 26 if not self.theme.is_dark else 75
            for idx, offset in enumerate((3.0, 1.5)):
                s_rect = rect.translated(0.0, offset).adjusted(-idx, -idx * 0.5, idx, idx)
                painter.setPen(Qt.PenStyle.NoPen)
                painter.setBrush(QColor(15, 23, 42, shadow_alpha // (idx + 1)))
                painter.drawRoundedRect(s_rect, radius + idx, radius + idx)

        # Card background & border
        card_path = QPainterPath()
        card_path.addRoundedRect(rect, radius, radius)

        if self.is_root:
            bg = QColor(self.theme.root_bg)
            border = QColor(self.theme.root_border)
            text_color = QColor(self.theme.root_text)
            muted_color = QColor(self.theme.root_text)
            muted_color.setAlpha(215)
        elif n_style == "filled":
            bg = QColor(self.branch_color)
            bg.setAlpha(36 if not self.theme.is_dark else 64)
            border = QColor(self.branch_color)
            text_color = QColor(self.theme.node_text)
            muted_color = QColor(self.theme.node_muted_text)
        elif n_style == "soft_card":
            bg = QColor(self.theme.node_bg)
            border = QColor(self.branch_color)
            border.setAlpha(120)
            text_color = QColor(self.theme.node_text)
            muted_color = QColor(self.theme.node_muted_text)
        elif n_style == "outline_card":
            bg = QColor(self.theme.canvas_bg)
            border = QColor(self.branch_color)
            text_color = QColor(self.theme.node_text)
            muted_color = QColor(self.theme.node_muted_text)
        elif n_style == "minimal":
            bg = QColor(self.theme.canvas_bg)
            border = QColor(self.theme.node_border)
            text_color = QColor(self.theme.node_text)
            muted_color = QColor(self.theme.node_muted_text)
        else:
            bg = QColor(self.theme.node_bg)
            border = QColor(self.branch_color if self.is_on_path else self.theme.node_border)
            text_color = QColor(self.theme.node_text)
            muted_color = QColor(self.theme.node_muted_text)

        if n_style != "minimal":
            painter.fillPath(card_path, QBrush(bg))

        # Left branch color accent bar on non-root cards
        if not self.is_root and n_style in ("rounded_card", "border_left", "soft_card"):
            painter.save()
            painter.setClipPath(card_path)
            painter.fillRect(QRectF(0.0, 0.0, 5.5, self.card_height), self.branch_color)
            painter.restore()

        # Selection / search / hover rings
        if self.is_active_search_hit:
            ring = QColor(self.theme.search_ring)
            painter.setPen(QPen(ring, 3.0))
            painter.drawRoundedRect(rect.adjusted(-1.5, -1.5, 1.5, 1.5), radius + 1.5, radius + 1.5)
        elif self.is_search_hit:
            ring = QColor(self.theme.search_ring)
            painter.setPen(QPen(ring, 2.0, Qt.PenStyle.DashLine))
            painter.drawRoundedRect(rect.adjusted(-1.0, -1.0, 1.0, 1.0), radius + 1.0, radius + 1.0)
        elif self.is_selected:
            ring = QColor(self.theme.selected_ring)
            painter.setPen(QPen(ring, 2.5))
            painter.drawRoundedRect(rect.adjusted(-1.0, -1.0, 1.0, 1.0), radius + 1.0, radius + 1.0)
        elif n_style == "minimal":
            painter.setPen(QPen(self.branch_color, 2.0))
            painter.drawLine(QPointF(6.0, self.card_height - 2.0), QPointF(self.card_width - 6.0, self.card_height - 2.0))
        else:
            pen_w = 1.6 if (self._hovered or self.is_on_path) else 1.15
            painter.setPen(QPen(border, pen_w))
            painter.drawRoundedRect(rect, radius, radius)

        # Text layout
        pad_x = 18.0
        pad_y = 12.0
        inner_w = max(80.0, self.card_width - pad_x * 2 - (16.0 if self.child_count > 0 else 0.0))

        fam = self.visual.font_family or "Segoe UI"
        t_sz = int(self.visual.title_size) + (1 if self.is_root else 0)
        title_font = QFont(fam, t_sz, QFont.Weight.DemiBold)
        painter.setFont(title_font)

        if self.is_masked and not self.is_root:
            painter.setPen(QColor(self.theme.node_muted_text))
            masked_rect = QRectF(pad_x, pad_y, inner_w, max(24.0, self.card_height - pad_y * 2 - 10.0))
            painter.drawText(
                masked_rect,
                int(Qt.TextFlag.TextWordWrap | Qt.AlignmentFlag.AlignCenter),
                "🔒 [Nhấn để tự nhớ / Lộ ý]",
            )
        else:
            painter.setPen(text_color)
            title_text = (
                f"{self.node_data.icon} {self.node_data.title}".strip()
                if self.node_data.icon
                else self.node_data.title
            )
            title_fm = QFontMetricsF(title_font)
            flags = int(Qt.TextFlag.TextWordWrap | Qt.AlignmentFlag.AlignLeft)
            t_bounds = title_fm.boundingRect(QRectF(0, 0, inner_w, 400.0), flags, title_text)
            t_rect = QRectF(pad_x, pad_y, inner_w, max(20.0, t_bounds.height()))
            painter.drawText(t_rect, flags, title_text)

            cursor_y = t_rect.bottom()

            show_summary = bool(self.node_data.summary.strip()) and (
                self.is_expanded or self.child_count == 0 or self.is_root
            )
            if show_summary:
                cursor_y += 6.0
                sum_font = QFont(fam, int(self.visual.body_size))
                painter.setFont(sum_font)
                painter.setPen(muted_color)
                sum_fm = QFontMetricsF(sum_font)
                max_sum_h = sum_fm.lineSpacing() * 4.0 + 2.0
                s_rect = QRectF(pad_x, cursor_y, inner_w, max_sum_h)
                painter.drawText(s_rect, flags, self.node_data.summary.strip())

        # Bookmark star in top-right if bookmarked
        if self.node_data.is_bookmarked:
            painter.setFont(QFont("Segoe UI", 9))
            painter.setPen(QColor("#F59E0B"))
            painter.drawText(QRectF(self.card_width - 26.0, 6.0, 20.0, 18.0), Qt.AlignmentFlag.AlignCenter, "★")

        # Child count badge at bottom
        if self.child_count > 0:
            badge_font = QFont("Segoe UI", 8, QFont.Weight.DemiBold)
            painter.setFont(badge_font)
            label = (
                f"{self.child_count} ý chính" if self.is_root else f"{self.child_count} ý nhỏ"
            )
            bfm = QFontMetricsF(badge_font)
            bw = bfm.horizontalAdvance(label) + 14.0
            bh = 18.0
            bx = self.card_width - bw - 14.0
            by = self.card_height - bh - 7.0
            badge_rect = QRectF(bx, by, bw, bh)

            if self.is_root:
                b_bg = QColor(255, 255, 255, 42)
                b_fg = QColor("#FFFFFF")
            else:
                b_bg = QColor(self.theme.badge_bg)
                b_fg = QColor(self.theme.badge_text)

            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(b_bg)
            painter.drawRoundedRect(badge_rect, 9.0, 9.0)
            painter.setPen(b_fg)
            painter.drawText(badge_rect, Qt.AlignmentFlag.AlignCenter, label)

            # Circular [+]/[-] toggle pill on right edge
            t_rect_btn = self.toggle_rect()
            btn_bg = self.branch_color if (self._toggle_hovered or self.is_expanded) else QColor(self.theme.node_bg)
            btn_border = self.branch_color if not self.is_root else QColor(self.theme.root_border)
            painter.setPen(QPen(btn_border, 1.5))
            painter.setBrush(btn_bg)
            painter.drawEllipse(t_rect_btn)

            painter.setFont(QFont("Segoe UI", 10, QFont.Weight.Bold))
            sign_color = (
                QColor("#FFFFFF")
                if (self._toggle_hovered or self.is_expanded)
                else btn_border
            )
            painter.setPen(sign_color)
            sign = "−" if self.is_expanded else "+"
            painter.drawText(t_rect_btn, Qt.AlignmentFlag.AlignCenter, sign)

        # Inline quick-add '+' circle button (used in Skeleton Builder Stage 1)
        if self.show_quick_add:
            a_rect = self.quick_add_rect()
            active_add = self._add_hovered or self.is_selected
            add_border = QColor("#22C55E") if self.theme.is_dark else QColor("#16A34A")
            if active_add:
                add_bg = QColor("#15803D") if not self._add_hovered else QColor("#16A34A")
                plus_color = QColor("#FFFFFF")
            else:
                add_bg = QColor("#14532D") if self.theme.is_dark else QColor("#DCFCE7")
                plus_color = QColor("#86EFAC") if self.theme.is_dark else QColor("#15803D")
            painter.setPen(QPen(add_border, 1.6))
            painter.setBrush(add_bg)
            painter.drawEllipse(a_rect)
            painter.setFont(QFont("Segoe UI", 11, QFont.Weight.Bold))
            painter.setPen(plus_color)
            painter.drawText(a_rect, Qt.AlignmentFlag.AlignCenter, "+")

    def hoverEnterEvent(self, event) -> None:
        self._hovered = True
        self._add_hovered = self.show_quick_add and self.quick_add_rect().adjusted(-3, -3, 3, 3).contains(event.pos())
        self._toggle_hovered = (
            not self._add_hovered
            and self.child_count > 0
            and self.toggle_rect().contains(event.pos())
        )
        if self._add_hovered or self._toggle_hovered:
            self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.update()
        super().hoverEnterEvent(event)

    def hoverMoveEvent(self, event) -> None:
        new_add = self.show_quick_add and self.quick_add_rect().adjusted(-3, -3, 3, 3).contains(event.pos())
        new_toggle = (
            not new_add
            and self.child_count > 0
            and self.toggle_rect().contains(event.pos())
        )
        if new_add != self._add_hovered or new_toggle != self._toggle_hovered:
            self._add_hovered = new_add
            self._toggle_hovered = new_toggle
            self.setCursor(
                Qt.CursorShape.PointingHandCursor
                if (new_add or new_toggle)
                else Qt.CursorShape.ArrowCursor
            )
            self.update()
        super().hoverMoveEvent(event)

    def hoverLeaveEvent(self, event) -> None:
        self._hovered = False
        self._toggle_hovered = False
        self._add_hovered = False
        self.setCursor(Qt.CursorShape.ArrowCursor)
        self.update()
        super().hoverLeaveEvent(event)

    def mousePressEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            if self.show_quick_add and self.quick_add_rect().adjusted(-4, -4, 4, 4).contains(event.pos()):
                event.accept()
                cb_add = self._callbacks.get("add_child")
                if cb_add:
                    cb_add(self.node_id)
                return
            if self.child_count > 0 and self.toggle_rect().adjusted(-4, -4, 4, 4).contains(event.pos()):
                event.accept()
                cb = self._callbacks.get("toggle_expand")
                if cb:
                    cb(self.node_id)
                return
            self._drag_origin = self.pos()
            self._was_dragged = False
            cb = self._callbacks.get("select")
            if cb:
                cb(self.node_id)
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event) -> None:
        super().mouseMoveEvent(event)
        if self._drag_origin is not None:
            delta = (self.pos() - self._drag_origin).manhattanLength()
            if delta > 6.0:
                self._was_dragged = True

    def mouseReleaseEvent(self, event) -> None:
        super().mouseReleaseEvent(event)
        if event.button() == Qt.MouseButton.LeftButton and self._drag_origin is not None:
            if self._was_dragged:
                cb = self._callbacks.get("moved")
                if cb:
                    cb(self.node_id, float(self.pos().x()), float(self.pos().y()))
            self._drag_origin = None
            self._was_dragged = False

    def mouseDoubleClickEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            if self.child_count > 0:
                cb = self._callbacks.get("toggle_expand")
                if cb:
                    cb(self.node_id)
                    return
            cb_edit = self._callbacks.get("focus_title_editor")
            if cb_edit:
                cb_edit(self.node_id)
        super().mouseDoubleClickEvent(event)

    def contextMenuEvent(self, event) -> None:
        cb_sel = self._callbacks.get("select")
        if cb_sel:
            cb_sel(self.node_id)
        menu = QMenu()
        act_add_child = menu.addAction("➕ Thêm ý con (Tab)")
        act_add_sib = None if self.is_root else menu.addAction("↳ Thêm ý cùng cấp (Enter)")
        menu.addSeparator()
        act_exp = menu.addAction("🌿 Mở rộng toàn nhánh") if self.child_count > 0 else None
        act_col = menu.addAction("📦 Thu gọn nhánh") if self.child_count > 0 else None
        if self.child_count > 0:
            menu.addSeparator()
        act_dup = None if self.is_root else menu.addAction("📑 Nhân bản nhánh")
        act_copy = menu.addAction("📋 Sao chép nhánh (Ctrl+C)")
        can_paste = bool(self._callbacks.get("can_paste") and self._callbacks["can_paste"]())
        act_paste = menu.addAction("📥 Dán làm ý con (Ctrl+V)") if can_paste else None
        menu.addSeparator()
        act_bm = menu.addAction(
            "☆ Bỏ đánh dấu quan trọng" if self.node_data.is_bookmarked else "⭐ Đánh dấu quan trọng"
        )
        act_topic = None if self.is_root else menu.addAction("🧭 Chuyển thành Chủ đề mới")
        act_del = None
        if not self.is_root:
            menu.addSeparator()
            act_del = menu.addAction("🗑 Xóa nhánh (Del)")

        chosen = menu.exec(event.screenPos())
        if chosen is None:
            return
        if chosen == act_add_child:
            self._callbacks["add_child"](self.node_id)
        elif chosen == act_add_sib:
            self._callbacks["add_sibling"](self.node_id)
        elif chosen == act_exp:
            self._callbacks["expand_branch"](self.node_id)
        elif chosen == act_col:
            self._callbacks["collapse_branch"](self.node_id)
        elif chosen == act_dup:
            self._callbacks["duplicate"](self.node_id)
        elif chosen == act_copy:
            self._callbacks["copy"](self.node_id)
        elif chosen == act_paste:
            self._callbacks["paste"](self.node_id)
        elif chosen == act_bm:
            self._callbacks["toggle_bookmark"](self.node_id)
        elif chosen == act_topic:
            self._callbacks["convert_to_topic"](self.node_id)
        elif chosen == act_del:
            self._callbacks["delete"](self.node_id)
