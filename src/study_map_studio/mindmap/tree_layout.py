"""Progressive Horizontal Tree Layout Engine (Left-to-Right, non-overlapping)."""

from __future__ import annotations

import math
from collections.abc import Callable

from study_map_studio.mindmap.models import (
    LayoutConfig,
    LayoutResult,
    NodeBox,
    NodeData,
    ViewStateData,
)

SizeMeasurer = Callable[[NodeData, int, bool, bool, LayoutConfig], tuple[float, float]]


def default_size_measurer(
    node: NodeData,
    child_count: int,
    is_root: bool,
    is_expanded: bool,
    cfg: LayoutConfig,
) -> tuple[float, float]:
    """Deterministic text-wrapping size estimator for headless layout & unit tests."""
    min_w = cfg.root_min_width if is_root else cfg.min_node_width
    max_w = cfg.root_max_width if is_root else cfg.max_node_width

    title_text = f"{node.icon} {node.title}".strip() if node.icon else node.title
    char_px = 8.4 if is_root else 7.6
    est_title_w = len(title_text) * char_px + cfg.padding_x * 2 + (36.0 if child_count > 0 else 12.0)
    width = max(min_w, min(max_w, est_title_w))

    inner_w = max(100.0, width - cfg.padding_x * 2 - (22.0 if child_count > 0 else 0.0))
    chars_per_line = max(14, int(inner_w / char_px))
    title_lines = max(1, math.ceil(len(title_text) / chars_per_line))
    line_h = 20.0 if is_root else 18.0
    height = cfg.padding_y * 2 + title_lines * line_h

    # Show short summary when expanded OR when leaf node has summary
    show_summary = bool(node.summary.strip()) and (is_expanded or child_count == 0 or is_root)
    if show_summary:
        sum_chars_line = max(16, int(inner_w / 6.7))
        sum_lines = min(4, max(1, math.ceil(len(node.summary.strip()) / sum_chars_line)))
        height += 6.0 + sum_lines * 15.5

    if child_count > 0:
        height += 20.0  # footer badge row ("3 ý chính" / "2 ý nhỏ")
    elif node.is_bookmarked:
        height += 6.0

    min_h = 66.0 if is_root else 46.0
    return round(width, 1), round(max(min_h, height), 1)


class HorizontalTreeLayoutEngine:
    """Computes variable-size Left-to-Right progressive tree coordinates with zero overlaps."""

    def __init__(self, config: LayoutConfig | None = None) -> None:
        self.config = config or LayoutConfig()

    def compute(
        self,
        nodes: dict[str, NodeData],
        root_id: str,
        view_state: ViewStateData,
        *,
        size_measurer: SizeMeasurer | None = None,
    ) -> LayoutResult:
        if not nodes or root_id not in nodes:
            return LayoutResult(
                boxes={},
                visible_ids=[],
                edges=[],
                depths={},
                child_counts={},
                bounds=(0.0, 0.0, 0.0, 0.0),
            )

        measurer = size_measurer or default_size_measurer

        # Build sorted children adjacency list (authoritative from nodes dict)
        children_map: dict[str, list[NodeData]] = {nid: [] for nid in nodes}
        for nd in nodes.values():
            if nd.parent_id and nd.parent_id in children_map:
                children_map[nd.parent_id].append(nd)
        for ch_list in children_map.values():
            ch_list.sort(key=lambda item: (item.sort_order, item.title))

        child_counts = {nid: len(ch_list) for nid, ch_list in children_map.items()}

        # Pass 1: Determine visible nodes respecting progressive expanded_ids
        visible_ids: list[str] = []
        depths: dict[str, int] = {}
        edges: list[tuple[str, str]] = []
        visible_children: dict[str, list[str]] = {}

        def visit_visible(nid: str, depth: int) -> None:
            visible_ids.append(nid)
            depths[nid] = depth
            vis_ch: list[str] = []
            if nid in view_state.expanded_ids:
                for ch in children_map.get(nid, []):
                    vis_ch.append(ch.id)
                    edges.append((nid, ch.id))
                    visit_visible(ch.id, depth + 1)
            visible_children[nid] = vis_ch

        visit_visible(root_id, 0)

        # Pass 2: Measure each visible node dynamically
        sizes: dict[str, tuple[float, float]] = {}
        for nid in visible_ids:
            nd = nodes[nid]
            c_cnt = child_counts.get(nid, 0)
            is_exp = nid in view_state.expanded_ids and c_cnt > 0
            sizes[nid] = measurer(nd, c_cnt, nid == root_id, is_exp, self.config)

        # Pass 3: Compute column X coordinates per depth level
        max_width_by_depth: dict[int, float] = {}
        for nid in visible_ids:
            d = depths[nid]
            w = sizes[nid][0]
            if w > max_width_by_depth.get(d, 0.0):
                max_width_by_depth[d] = w

        col_x: dict[int, float] = {0: 0.0}
        max_depth = max(depths.values()) if depths else 0
        for d in range(1, max_depth + 1):
            col_x[d] = col_x[d - 1] + max_width_by_depth.get(d - 1, 220.0) + self.config.level_gap

        # Pass 4: Bottom-up subtree height calculation
        subtree_heights: dict[str, float] = {}

        def calc_subtree_height(nid: str) -> float:
            node_h = sizes[nid][1]
            ch_ids = visible_children.get(nid, [])
            if not ch_ids:
                subtree_heights[nid] = node_h
                return node_h
            gap = self.config.branch_gap if depths[nid] == 0 else self.config.sibling_gap
            total_ch_h = sum(calc_subtree_height(cid) for cid in ch_ids) + gap * (len(ch_ids) - 1)
            h = max(node_h, total_ch_h)
            subtree_heights[nid] = h
            return h

        calc_subtree_height(root_id)

        # Pass 5: Top-down centered vertical placement
        auto_y: dict[str, float] = {}

        def place_y(nid: str, top_y: float) -> None:
            node_h = sizes[nid][1]
            sub_h = subtree_heights[nid]
            ch_ids = visible_children.get(nid, [])
            if not ch_ids:
                auto_y[nid] = top_y + (sub_h - node_h) / 2.0
                return

            gap = self.config.branch_gap if depths[nid] == 0 else self.config.sibling_gap
            total_ch_h = sum(subtree_heights[cid] for cid in ch_ids) + gap * (len(ch_ids) - 1)
            cursor_y = top_y + max(0.0, (sub_h - total_ch_h) / 2.0)
            for cid in ch_ids:
                place_y(cid, cursor_y)
                cursor_y += subtree_heights[cid] + gap

            first_cy = auto_y[ch_ids[0]] + sizes[ch_ids[0]][1] / 2.0
            last_cy = auto_y[ch_ids[-1]] + sizes[ch_ids[-1]][1] / 2.0
            children_mid_y = (first_cy + last_cy) / 2.0
            auto_y[nid] = children_mid_y - node_h / 2.0

        place_y(root_id, 0.0)

        # Shift so Root vertical center sits at y = 0.0
        root_center_y = auto_y[root_id] + sizes[root_id][1] / 2.0
        boxes: dict[str, NodeBox] = {}
        for nid in visible_ids:
            nd = nodes[nid]
            w, h = sizes[nid]
            ax = col_x[depths[nid]]
            ay = auto_y[nid] - root_center_y
            if view_state.layout_mode == "manual" and nd.manual_x is not None and nd.manual_y is not None:
                boxes[nid] = NodeBox(x=float(nd.manual_x), y=float(nd.manual_y), width=w, height=h)
            else:
                boxes[nid] = NodeBox(x=round(ax, 2), y=round(ay, 2), width=w, height=h)

        min_x = min(b.x for b in boxes.values())
        min_y = min(b.y for b in boxes.values())
        max_x = max(b.right for b in boxes.values())
        max_y = max(b.bottom for b in boxes.values())

        return LayoutResult(
            boxes=boxes,
            visible_ids=visible_ids,
            edges=edges,
            depths=depths,
            child_counts=child_counts,
            bounds=(min_x, min_y, max_x, max_y),
        )
