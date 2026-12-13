"""Vector SVG Exporter using QSvgGenerator."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QRectF, QSize
from PySide6.QtGui import QPainter
from PySide6.QtSvg import QSvgGenerator

from study_map_studio.export.models import ExportOptions
from study_map_studio.export.scene_renderer import build_export_scene
from study_map_studio.services.mindmap_service import MindmapAggregate


def export_mindmap_svg(
    agg: MindmapAggregate,
    dest_path: Path,
    options: ExportOptions,
) -> Path:
    dest = Path(dest_path)
    dest.parent.mkdir(parents=True, exist_ok=True)
    scene, rect = build_export_scene(agg, options)

    w = max(120, int(round(rect.width() * max(0.5, options.scale))))
    h = max(80, int(round(rect.height() * max(0.5, options.scale))))

    gen = QSvgGenerator()
    gen.setFileName(str(dest))
    gen.setSize(QSize(w, h))
    gen.setViewBox(QRectF(0, 0, w, h))
    gen.setTitle(agg.title)
    gen.setDescription("Exported by StudyMap Studio")

    painter = QPainter(gen)
    painter.setRenderHints(
        QPainter.RenderHint.Antialiasing | QPainter.RenderHint.TextAntialiasing
    )
    scene.render(painter, QRectF(0, 0, w, h), rect)
    painter.end()
    return dest
