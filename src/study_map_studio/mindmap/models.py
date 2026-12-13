"""Headless data structures for Mindmap nodes, view state, and layout geometry."""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(slots=True)
class NodeData:
    id: str
    parent_id: str | None
    title: str
    summary: str = ""
    detail: str = ""
    keywords: list[str] = field(default_factory=list)
    notes: str = ""
    sort_order: int = 0
    depth: int = 0
    node_type: str = "branch"
    color: str | None = None
    icon: str | None = None
    manual_x: float | None = None
    manual_y: float | None = None
    is_bookmarked: bool = False


@dataclass(slots=True)
class MindmapVisualOptions:
    node_style: str = "rounded_card"  # rounded_card | soft_card | outline_card | minimal | filled | border_left
    bg_style: str = "theme"  # theme | solid | gradient | grid | dots | paper | transparent
    font_family: str = "Segoe UI"
    title_size: int = 10
    body_size: int = 9
    border_radius: float = 10.0
    connector_width: float = 2.0


@dataclass(slots=True)
class ViewStateData:
    expanded_ids: set[str] = field(default_factory=set)
    selected_node_id: str | None = None
    zoom_level: float = 1.0
    pan_x: float = 0.0
    pan_y: float = 0.0
    layout_mode: str = "auto"  # "auto" | "manual"
    theme_id: str = "ocean_blue"
    connector_style: str = "bezier"  # "bezier" | "orthogonal"
    visual: MindmapVisualOptions = field(default_factory=MindmapVisualOptions)


@dataclass(slots=True)
class LayoutConfig:
    level_gap: float = 84.0
    sibling_gap: float = 18.0
    branch_gap: float = 34.0
    min_node_width: float = 190.0
    max_node_width: float = 290.0
    root_min_width: float = 240.0
    root_max_width: float = 320.0
    padding_x: float = 18.0
    padding_y: float = 12.0


@dataclass(slots=True)
class NodeBox:
    x: float
    y: float
    width: float
    height: float

    @property
    def right(self) -> float:
        return self.x + self.width

    @property
    def bottom(self) -> float:
        return self.y + self.height

    @property
    def center_y(self) -> float:
        return self.y + self.height / 2.0


@dataclass(slots=True)
class LayoutResult:
    boxes: dict[str, NodeBox]
    visible_ids: list[str]
    edges: list[tuple[str, str]]
    depths: dict[str, int]
    child_counts: dict[str, int]
    bounds: tuple[float, float, float, float]  # min_x, min_y, max_x, max_y
