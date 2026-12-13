"""Multi-page & Split-by-Branch PDF Exporter using QPdfWriter."""

from __future__ import annotations

import copy
from pathlib import Path

from PySide6.QtCore import QMarginsF, QRectF, QSizeF, Qt
from PySide6.QtGui import QColor, QFont, QPageLayout, QPageSize, QPainter, QPdfWriter

from study_map_studio.export.models import ExportOptions
from study_map_studio.export.scene_renderer import build_export_scene
from study_map_studio.services.mindmap_service import MindmapAggregate


def _resolve_page_layout(options: ExportOptions) -> QPageLayout:
    size_key = options.page_size.upper()
    if size_key == "A4_PORTRAIT":
        ps = QPageSize(QPageSize.PageSizeId.A4)
        orient = QPageLayout.Orientation.Portrait
    elif size_key == "A3_LANDSCAPE":
        ps = QPageSize(QPageSize.PageSizeId.A3)
        orient = QPageLayout.Orientation.Landscape
    elif size_key == "POSTER":
        ps = QPageSize(QSizeF(594.0, 420.0), QPageSize.Unit.Millimeter, "Poster A2")
        orient = QPageLayout.Orientation.Landscape
    elif size_key == "CUSTOM":
        w_mm = max(120.0, float(options.custom_width_mm))
        h_mm = max(120.0, float(options.custom_height_mm))
        ps = QPageSize(QSizeF(w_mm, h_mm), QPageSize.Unit.Millimeter, "Custom")
        orient = (
            QPageLayout.Orientation.Landscape
            if w_mm >= h_mm
            else QPageLayout.Orientation.Portrait
        )
    else:
        ps = QPageSize(QPageSize.PageSizeId.A4)
        orient = QPageLayout.Orientation.Landscape

    return QPageLayout(ps, orient, QMarginsF(12, 12, 12, 12), QPageLayout.Unit.Millimeter)


def export_mindmap_pdf(
    agg: MindmapAggregate,
    dest_path: Path,
    options: ExportOptions,
) -> Path:
    dest = Path(dest_path)
    dest.parent.mkdir(parents=True, exist_ok=True)

    writer = QPdfWriter(str(dest))
    writer.setResolution(max(150, min(300, options.dpi)))
    writer.setPageLayout(_resolve_page_layout(options))
    writer.setTitle(agg.title)

    painter = QPainter(writer)
    painter.setRenderHints(
        QPainter.RenderHint.Antialiasing
        | QPainter.RenderHint.TextAntialiasing
        | QPainter.RenderHint.SmoothPixmapTransform
    )

    pages_spec: list[tuple[str, ExportOptions, str | None]] = []
    # Determine whether to split large multi-branch trees across pages
    depth1_branches = sorted(
        [n for n in agg.nodes.values() if n.parent_id == agg.root_node_id],
        key=lambda x: x.sort_order,
    )
    should_split = (
        options.split_by_main_branch
        and options.scope in ("all", "current_view")
        and len(depth1_branches) >= 2
        and len(agg.nodes) > 6
    )

    if should_split:
        ov_opts = copy.deepcopy(options)
        ov_opts.scope = "level_1"
        pages_spec.append((f"{agg.title} — Tổng quan", ov_opts, None))
        for br in depth1_branches:
            br_opts = copy.deepcopy(options)
            br_opts.scope = "all"
            pages_spec.append((f"Nhánh: {br.title}", br_opts, br.id))
    else:
        pages_spec.append((agg.title, options, None))

    total_pages = len(pages_spec) + (1 if options.include_sources and agg.sources else 0)
    page_rect = writer.pageLayout().paintRectPixels(writer.resolution())

    for idx, (sub_title, p_opts, branch_id) in enumerate(pages_spec, start=1):
        if idx > 1:
            writer.newPage()
        scene, s_rect = build_export_scene(agg, p_opts, root_override_id=branch_id)
        _draw_pdf_header_footer(
            painter,
            page_rect,
            title=sub_title if options.include_title else "",
            subject=options.subject_name if options.include_subject_info else "",
            page_text=f"Trang {idx}/{total_pages}" if options.include_page_numbers else "",
            resolution=writer.resolution(),
        )
        top_offset = int(writer.resolution() * 0.55) if (options.include_title or options.include_subject_info) else 20
        bot_offset = int(writer.resolution() * 0.32) if options.include_page_numbers else 20
        avail = QRectF(
            16,
            top_offset,
            max(100, page_rect.width() - 32),
            max(100, page_rect.height() - top_offset - bot_offset),
        )
        # Keep aspect ratio centered inside available page region
        scale = min(avail.width() / max(1.0, s_rect.width()), avail.height() / max(1.0, s_rect.height()))
        draw_w = s_rect.width() * scale
        draw_h = s_rect.height() * scale
        target = QRectF(
            avail.x() + (avail.width() - draw_w) / 2.0,
            avail.y() + (avail.height() - draw_h) / 2.0,
            draw_w,
            draw_h,
        )
        scene.render(painter, target, s_rect)

    if options.include_sources and agg.sources:
        writer.newPage()
        _draw_pdf_header_footer(
            painter,
            page_rect,
            title=f"{agg.title} — Tài liệu tham khảo",
            subject=options.subject_name if options.include_subject_info else "",
            page_text=f"Trang {total_pages}/{total_pages}" if options.include_page_numbers else "",
            resolution=writer.resolution(),
        )
        y_cursor = int(writer.resolution() * 0.70)
        painter.setFont(QFont("Segoe UI", 10))
        painter.setPen(QColor("#1E293B"))
        for s_idx, src in enumerate(agg.sources, start=1):
            line = f"{s_idx}. {src.source_title}"
            if src.page_ref:
                line += f" (Trang {src.page_ref})"
            if src.chapter_ref:
                line += f" — {src.chapter_ref}"
            painter.drawText(
                QRectF(28, y_cursor, page_rect.width() - 56, 60),
                int(Qt.TextFlag.TextWordWrap),
                line,
            )
            y_cursor += 54

    painter.end()
    return dest


def _draw_pdf_header_footer(
    painter: QPainter,
    page_rect,
    *,
    title: str,
    subject: str,
    page_text: str,
    resolution: int,
) -> None:
    painter.save()
    if title:
        painter.setFont(QFont("Segoe UI", 12, QFont.Weight.Bold))
        painter.setPen(QColor("#0F172A"))
        painter.drawText(
            QRectF(16, 6, page_rect.width() - 32, int(resolution * 0.30)),
            int(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter),
            title,
        )
    if subject:
        painter.setFont(QFont("Segoe UI", 9))
        painter.setPen(QColor("#475569"))
        painter.drawText(
            QRectF(16, int(resolution * 0.28), page_rect.width() - 32, int(resolution * 0.22)),
            int(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter),
            f"Môn học: {subject}",
        )
    if page_text:
        painter.setFont(QFont("Segoe UI", 9))
        painter.setPen(QColor("#64748B"))
        painter.drawText(
            QRectF(16, page_rect.height() - int(resolution * 0.26), page_rect.width() - 32, int(resolution * 0.22)),
            int(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter),
            page_text,
        )
    painter.restore()
