"""Scoped Mindmap scene builder and offscreen high-DPI raster renderer."""

from __future__ import annotations

import copy

from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QColor, QImage, QPainter, QPixmap

from study_map_studio.export.models import ExportOptions
from study_map_studio.mindmap.engine import MindmapDocumentController
from study_map_studio.mindmap.models import NodeData, ViewStateData
from study_map_studio.mindmap.scene import MindmapScene
from study_map_studio.mindmap.themes import get_mindmap_theme
from study_map_studio.services.mindmap_service import MindmapAggregate


def filter_aggregate_by_scope(
    agg: MindmapAggregate,
    options: ExportOptions,
    *,
    root_override_id: str | None = None,
) -> tuple[str, dict[str, NodeData], ViewStateData]:
    """Produce a clean (root_id, nodes, view_state) filtered by export scope."""
    nodes = copy.deepcopy(agg.nodes)
    vs = copy.deepcopy(agg.view_state)
    if options.theme_id:
        vs.theme_id = options.theme_id
    vs.visual = copy.deepcopy(options.visual)
    if options.transparent_background:
        vs.visual.bg_style = "transparent"

    root_id = root_override_id or agg.root_node_id
    scope = options.scope

    if root_override_id and root_override_id in nodes:
        # Subtree rooted at branch node
        scope_nodes = _collect_subtree(nodes, root_override_id)
        scope_nodes[root_override_id].parent_id = None
        vs.expanded_ids = {nid for nid in scope_nodes}
        return root_override_id, scope_nodes, vs

    if scope == "selected_node" and options.selected_node_id in nodes:
        nid = options.selected_node_id or root_id
        single = copy.deepcopy(nodes[nid])
        single.parent_id = None
        single.depth = 0
        vs.expanded_ids = set()
        return nid, {nid: single}, vs

    if scope == "selected_branch" and options.selected_node_id in nodes:
        nid = options.selected_node_id or root_id
        sub = _collect_subtree(nodes, nid)
        sub[nid].parent_id = None
        vs.expanded_ids = set(sub.keys())
        return nid, sub, vs

    if scope == "current_view":
        return root_id, nodes, vs

    if scope in ("level_1", "level_2", "level_3"):
        max_lvl = int(scope.split("_")[1])
        vs.expanded_ids = {
            nid for nid, nd in nodes.items() if nd.depth < max_lvl
        }
        return root_id, nodes, vs

    # Default: all
    vs.expanded_ids = set(nodes.keys())
    return root_id, nodes, vs


def _collect_subtree(nodes: dict[str, NodeData], start_id: str) -> dict[str, NodeData]:
    children_map: dict[str | None, list[str]] = {}
    for nd in nodes.values():
        children_map.setdefault(nd.parent_id, []).append(nd.id)
    sub: dict[str, NodeData] = {}
    stack = [start_id]
    while stack:
        cur = stack.pop()
        if cur in nodes:
            sub[cur] = copy.deepcopy(nodes[cur])
            stack.extend(children_map.get(cur, []))
    return sub


def build_export_scene(
    agg: MindmapAggregate,
    options: ExportOptions,
    *,
    root_override_id: str | None = None,
) -> tuple[MindmapScene, QRectF]:
    """Build an offscreen MindmapScene ready to render cleanly without clipping."""
    root_id, nodes, vs = filter_aggregate_by_scope(
        agg, options, root_override_id=root_override_id
    )
    ctrl = MindmapDocumentController()
    ctrl.load_document(agg.mindmap_id, agg.title, agg.status, root_id, nodes, vs)
    scene = MindmapScene(ctrl)
    scene.transparent_background = bool(options.transparent_background)
    layout = scene.rebuild()
    min_x, min_y, max_x, max_y = layout.bounds
    pad = float(max(16, options.margin_px))
    content_rect = QRectF(
        min_x - pad,
        min_y - pad,
        max(120.0, (max_x - min_x) + pad * 2),
        max(80.0, (max_y - min_y) + pad * 2),
    )
    return scene, content_rect


def render_scene_to_qimage(
    scene: MindmapScene,
    content_rect: QRectF,
    options: ExportOptions,
) -> QImage:
    """Render MindmapScene into a crisp high-DPI QImage."""
    dpi_scale = max(1.0, (options.dpi / 96.0) * max(0.4, options.scale))
    # Cap pixel dimensions safely so poster graphs remain fast and within RAM
    w_px = max(64, int(round(content_rect.width() * dpi_scale)))
    h_px = max(64, int(round(content_rect.height() * dpi_scale)))
    max_dim = 6400
    if max(w_px, h_px) > max_dim:
        shrink = max_dim / max(w_px, h_px)
        w_px = max(64, int(round(w_px * shrink)))
        h_px = max(64, int(round(h_px * shrink)))

    image = QImage(w_px, h_px, QImage.Format.Format_ARGB32_Premultiplied)
    if options.transparent_background:
        image.fill(Qt.GlobalColor.transparent)
    else:
        theme = get_mindmap_theme(scene.controller.view_state.theme_id)
        image.fill(QColor(theme.canvas_bg))

    painter = QPainter(image)
    painter.setRenderHints(
        QPainter.RenderHint.Antialiasing
        | QPainter.RenderHint.TextAntialiasing
        | QPainter.RenderHint.SmoothPixmapTransform
    )
    scene.render(painter, QRectF(0, 0, w_px, h_px), content_rect)
    painter.end()
    return image


def render_preview_pixmap(agg: MindmapAggregate, options: ExportOptions) -> QPixmap:
    preview_opts = copy.deepcopy(options)
    preview_opts.dpi = 120
    scene, rect = build_export_scene(agg, preview_opts)
    img = render_scene_to_qimage(scene, rect, preview_opts)
    return QPixmap.fromImage(img)
