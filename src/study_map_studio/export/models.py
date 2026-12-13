"""Export configuration dataclasses."""

from __future__ import annotations

from dataclasses import dataclass, field

from study_map_studio.mindmap.models import MindmapVisualOptions


@dataclass(slots=True)
class ExportOptions:
    export_format: str = "png"  # png | svg | pdf | docx
    scope: str = "all"  # current_view | all | selected_branch | selected_node | level_1 | level_2 | level_3
    selected_node_id: str | None = None
    theme_id: str | None = None
    transparent_background: bool = False
    dpi: int = 220
    scale: float = 1.0
    margin_px: int = 36
    page_size: str = "A4_LANDSCAPE"  # A4_PORTRAIT | A4_LANDSCAPE | A3_LANDSCAPE | POSTER | CUSTOM
    custom_width_mm: int = 420
    custom_height_mm: int = 297
    split_by_main_branch: bool = True
    include_title: bool = True
    include_subject_info: bool = True
    include_page_numbers: bool = True
    include_sources: bool = True
    page_break_per_question: bool = True
    subject_name: str = ""
    course_name: str = ""
    outline_title: str = ""
    visual: MindmapVisualOptions = field(default_factory=MindmapVisualOptions)
