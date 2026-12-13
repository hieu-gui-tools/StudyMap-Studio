"""Eight curated Mindmap Themes with branch color inheritance."""

from __future__ import annotations

from dataclasses import dataclass

from PySide6.QtGui import QColor

from study_map_studio.mindmap.models import NodeData


@dataclass(slots=True, frozen=True)
class MindmapTheme:
    id: str
    name: str
    canvas_bg: str
    canvas_pattern: str  # "solid" | "dots" | "grid"
    pattern_color: str
    root_bg: str
    root_border: str
    root_text: str
    node_bg: str
    node_border: str
    node_text: str
    node_muted_text: str
    selected_ring: str
    search_ring: str
    badge_bg: str
    badge_text: str
    branch_palette: tuple[str, ...]
    is_dark: bool = False


MINDMAP_THEMES: dict[str, MindmapTheme] = {
    "ocean_blue": MindmapTheme(
        id="ocean_blue",
        name="Ocean Blue",
        canvas_bg="#F1F6FA",
        canvas_pattern="dots",
        pattern_color="#CBD5E1",
        root_bg="#0B6E8C",
        root_border="#075068",
        root_text="#FFFFFF",
        node_bg="#FFFFFF",
        node_border="#CBD5E1",
        node_text="#0F172A",
        node_muted_text="#475569",
        selected_ring="#0284C7",
        search_ring="#F59E0B",
        badge_bg="#E0F2FE",
        badge_text="#0369A1",
        branch_palette=(
            "#0284C7",
            "#0D9488",
            "#2563EB",
            "#7C3AED",
            "#D97706",
            "#059669",
            "#DB2777",
            "#4F46E5",
        ),
    ),
    "professional_navy": MindmapTheme(
        id="professional_navy",
        name="Professional Navy",
        canvas_bg="#F3F5F9",
        canvas_pattern="grid",
        pattern_color="#E2E8F0",
        root_bg="#1E3A5F",
        root_border="#142944",
        root_text="#FFFFFF",
        node_bg="#FFFFFF",
        node_border="#CBD5E1",
        node_text="#1E293B",
        node_muted_text="#64748B",
        selected_ring="#1D4ED8",
        search_ring="#EA580C",
        badge_bg="#DBEAFE",
        badge_text="#1E40AF",
        branch_palette=(
            "#1D4ED8",
            "#0F766E",
            "#4338CA",
            "#B45309",
            "#0369A1",
            "#6D28D9",
            "#15803D",
            "#BE123C",
        ),
    ),
    "medical_teal": MindmapTheme(
        id="medical_teal",
        name="Medical Teal",
        canvas_bg="#F0F9F8",
        canvas_pattern="dots",
        pattern_color="#BFE3DF",
        root_bg="#0F766E",
        root_border="#115E59",
        root_text="#FFFFFF",
        node_bg="#FFFFFF",
        node_border="#B7DDD9",
        node_text="#134E4A",
        node_muted_text="#4D6D6A",
        selected_ring="#0D9488",
        search_ring="#D97706",
        badge_bg="#CCFBF1",
        badge_text="#0F766E",
        branch_palette=(
            "#0D9488",
            "#0284C7",
            "#059669",
            "#2563EB",
            "#D97706",
            "#7C3AED",
            "#E11D48",
            "#0891B2",
        ),
    ),
    "academic_paper": MindmapTheme(
        id="academic_paper",
        name="Academic Paper",
        canvas_bg="#FAF7F0",
        canvas_pattern="grid",
        pattern_color="#E9E2D2",
        root_bg="#2C3E50",
        root_border="#1A252F",
        root_text="#FDFBF7",
        node_bg="#FFFEFA",
        node_border="#D6CEBE",
        node_text="#1F2933",
        node_muted_text="#5C6470",
        selected_ring="#9A3412",
        search_ring="#D97706",
        badge_bg="#F3EAD8",
        badge_text="#7C2D12",
        branch_palette=(
            "#9A3412",
            "#1E40AF",
            "#166534",
            "#6B21A8",
            "#B45309",
            "#0F766E",
            "#9F1239",
            "#374151",
        ),
    ),
    "forest_green": MindmapTheme(
        id="forest_green",
        name="Forest Green",
        canvas_bg="#F1F8F3",
        canvas_pattern="dots",
        pattern_color="#C5DFCC",
        root_bg="#166534",
        root_border="#14532D",
        root_text="#FFFFFF",
        node_bg="#FFFFFF",
        node_border="#C7DEC9",
        node_text="#14281D",
        node_muted_text="#4A6454",
        selected_ring="#15803D",
        search_ring="#CA8A04",
        badge_bg="#DCFCE7",
        badge_text="#166534",
        branch_palette=(
            "#15803D",
            "#0D9488",
            "#0369A1",
            "#65A30D",
            "#B45309",
            "#4F46E5",
            "#059669",
            "#BE185D",
        ),
    ),
    "minimal_white": MindmapTheme(
        id="minimal_white",
        name="Minimal White",
        canvas_bg="#FFFFFF",
        canvas_pattern="solid",
        pattern_color="#E5E7EB",
        root_bg="#111827",
        root_border="#030712",
        root_text="#FFFFFF",
        node_bg="#FFFFFF",
        node_border="#D1D5DB",
        node_text="#111827",
        node_muted_text="#6B7280",
        selected_ring="#2563EB",
        search_ring="#F59E0B",
        badge_bg="#F3F4F6",
        badge_text="#374151",
        branch_palette=(
            "#2563EB",
            "#059669",
            "#7C3AED",
            "#DC2626",
            "#D97706",
            "#0891B2",
            "#4F46E5",
            "#4B5563",
        ),
    ),
    "dark_graphite": MindmapTheme(
        id="dark_graphite",
        name="Dark Graphite",
        canvas_bg="#14181F",
        canvas_pattern="dots",
        pattern_color="#28313F",
        root_bg="#0B6E8C",
        root_border="#38BDF8",
        root_text="#F8FAFC",
        node_bg="#1E242E",
        node_border="#334155",
        node_text="#E2E8F0",
        node_muted_text="#94A3B8",
        selected_ring="#38BDF8",
        search_ring="#FBBF24",
        badge_bg="#1E3A5F",
        badge_text="#7DD3FC",
        branch_palette=(
            "#38BDF8",
            "#2DD4BF",
            "#818CF8",
            "#34D399",
            "#FBBF24",
            "#F472B6",
            "#FB923C",
            "#A78BFA",
        ),
        is_dark=True,
    ),
    "warm_pastel": MindmapTheme(
        id="warm_pastel",
        name="Warm Pastel",
        canvas_bg="#FDF8F4",
        canvas_pattern="dots",
        pattern_color="#E8D8CA",
        root_bg="#7C2D12",
        root_border="#5C200B",
        root_text="#FFFBF7",
        node_bg="#FFFFFF",
        node_border="#E7D8CB",
        node_text="#292524",
        node_muted_text="#78716C",
        selected_ring="#C2410C",
        search_ring="#D97706",
        badge_bg="#FFEDD5",
        badge_text="#9A3412",
        branch_palette=(
            "#EA580C",
            "#0D9488",
            "#2563EB",
            "#9333EA",
            "#16A34A",
            "#DB2777",
            "#CA8A04",
            "#4F46E5",
        ),
    ),
}


def get_mindmap_theme(theme_id: str | None) -> MindmapTheme:
    if theme_id and theme_id in MINDMAP_THEMES:
        return MINDMAP_THEMES[theme_id]
    return MINDMAP_THEMES["ocean_blue"]


def get_branch_color(
    node_id: str,
    nodes: dict[str, NodeData],
    root_id: str,
    theme: MindmapTheme,
    depth_1_index_map: dict[str, int],
) -> QColor:
    """Resolve branch color: custom node color -> depth-1 ancestor color -> softer tint."""
    nd = nodes.get(node_id)
    if nd is None:
        return QColor(theme.branch_palette[0])
    if nd.color:
        return QColor(nd.color)
    if node_id == root_id:
        return QColor(theme.root_border)

    # Walk up to depth-1 ancestor
    cur: NodeData | None = nd
    depth_offset = 0
    while cur is not None and cur.parent_id is not None and cur.parent_id != root_id:
        if cur.color:
            base = QColor(cur.color)
            return _soften_for_depth(base, depth_offset, theme.is_dark)
        cur = nodes.get(cur.parent_id)
        depth_offset += 1

    if cur is not None and cur.parent_id == root_id:
        if cur.color:
            base = QColor(cur.color)
        else:
            idx = depth_1_index_map.get(cur.id, 0) % len(theme.branch_palette)
            base = QColor(theme.branch_palette[idx])
        return _soften_for_depth(base, depth_offset, theme.is_dark)

    return QColor(theme.branch_palette[0])


def _soften_for_depth(base: QColor, depth_offset: int, is_dark: bool) -> QColor:
    if depth_offset <= 0:
        return base
    c = QColor(base)
    if is_dark:
        c = c.darker(100 + min(30, depth_offset * 10))
    else:
        c = c.lighter(100 + min(35, depth_offset * 10))
    return c
