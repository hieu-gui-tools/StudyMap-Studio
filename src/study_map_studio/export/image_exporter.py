"""High-DPI PNG Exporter."""

from __future__ import annotations

from pathlib import Path

from study_map_studio.export.models import ExportOptions
from study_map_studio.export.scene_renderer import build_export_scene, render_scene_to_qimage
from study_map_studio.services.mindmap_service import MindmapAggregate


def export_mindmap_png(
    agg: MindmapAggregate,
    dest_path: Path,
    options: ExportOptions,
) -> Path:
    dest = Path(dest_path)
    dest.parent.mkdir(parents=True, exist_ok=True)
    scene, rect = build_export_scene(agg, options)
    image = render_scene_to_qimage(scene, rect, options)
    image.save(str(dest), "PNG")
    return dest
