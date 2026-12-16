"""High-readability AI Professor lecture PDF exporter (HTML -> high-DPI QImage pages -> A4 PDF)."""

from __future__ import annotations

import os
import re
import uuid
from pathlib import Path

import fitz
from PySide6.QtCore import QBuffer, QIODevice, QRectF, QSizeF, Qt
from PySide6.QtGui import QColor, QFont, QFontMetrics, QImage, QPainter, QPen, QTextDocument

from study_map_studio.learning.media_renderer import register_media_on_document
from study_map_studio.learning.professor_explainer import render_professor_html_with_media

_A4_WIDTH_PT = 595.28
_A4_HEIGHT_PT = 841.89

MODE_FILE_SUFFIXES: dict[str, str] = {
    "deep_mechanism": "BanChat_CoChe",
    "deduce_without_rote": "TuSuyLuan",
    "feynman_analogy": "AnDu_Feynman",
    "cause_effect_clinical": "ChuoiNhanQua",
    "compare_traps": "SoSanh_BayThi",
    "socratic_coach": "HoiNguoc_Socratic",
}


def sanitize_pdf_filename(
    text: str,
    *,
    default: str = "GiaoSuAI_BaiGiang",
    max_len: int = 48,
) -> str:
    """Return a clean Windows-safe file stem truncated at word boundary without extension."""
    cleaned = re.sub(r'[<>:"/\\|?*\x00-\x1f]', " ", str(text or ""))
    cleaned = re.sub(r"\s+", " ", cleaned).strip(" ._-")
    if not cleaned:
        return default
    cap = max(8, int(max_len))
    if len(cleaned) <= cap:
        return cleaned
    cut = cleaned[:cap]
    if " " in cut:
        last_space = cut.rfind(" ")
        if last_space >= cap // 2:
            cut = cut[:last_space]
    return cut.strip(" ._-") or cleaned[:cap].strip(" ._-") or default


def build_professor_pdf_filename(
    title: str,
    mode_id: str,
    *,
    max_stem_len: int = 64,
) -> str:
    """Build `<Prefix>_<ShortTitle>_<MethodSuffix>.pdf` capped safely to avoid path length errors."""
    prefix = "GiaoSuAI"
    suffix = MODE_FILE_SUFFIXES.get(mode_id) or sanitize_pdf_filename(
        mode_id,
        default="BaiGiang",
        max_len=18,
    )
    title_budget = max(12, int(max_stem_len) - len(prefix) - len(suffix) - 2)
    safe_title = sanitize_pdf_filename(title, default="BaiGiang", max_len=title_budget)
    stem = f"{prefix}_{safe_title}_{suffix}"
    if len(stem) > max_stem_len:
        stem = stem[:max_stem_len].rstrip(" ._")
    return f"{stem}.pdf"


def resolve_pdf_export_dir(
    configured_dir: str | Path | None,
    fallback_dir: Path,
    subject_name: str = "",
    *,
    create: bool = True,
) -> Path:
    """Resolve the target PDF export directory, appending a subject subfolder when available."""
    raw = str(configured_dir or "").strip()
    base_dir = Path(raw) if raw else Path(fallback_dir)
    subj = str(subject_name or "").strip()
    target = (
        base_dir / sanitize_pdf_filename(subj, default="Chua_phan_mon", max_len=48)
        if subj
        else base_dir
    )
    if create:
        target.mkdir(parents=True, exist_ok=True)
    return target


def render_lecture_page_images(
    markdown_text: str,
    *,
    title: str,
    subtitle: str = "",
    dark: bool = False,
    dpi: int = 200,
    cache_dir: Path | None = None,
) -> list[QImage]:
    """Render styled Professor Markdown (with KaTeX & SVG/images) into high-DPI A4 QImage pages."""
    clamped_dpi = max(120, min(300, int(dpi)))
    page_w = int(round(8.2677 * clamped_dpi))
    page_h = int(round(11.6929 * clamped_dpi))
    margin_x = int(round(clamped_dpi * 0.42))
    header_h = int(round(clamped_dpi * 0.58))
    footer_h = int(round(clamped_dpi * 0.34))
    content_w_px = max(200, page_w - 2 * margin_x)
    content_h_px = max(200, page_h - header_h - footer_h)

    logical_w = 700.0
    scale = content_w_px / logical_w
    logical_h = content_h_px / scale

    bg = "#181B24" if dark else "#FFFFFF"
    fg = "#E6EDF3" if dark else "#0F172A"
    muted = "#94A3B8" if dark else "#475569"
    line_col = "#2E3440" if dark else "#CBD5E1"
    accent = "#89B4FA" if dark else "#1D4ED8"

    html_str, media = render_professor_html_with_media(markdown_text, dark=dark)
    doc = QTextDocument()
    doc.setDefaultFont(QFont("Segoe UI", 10))
    doc.setDocumentMargin(8.0)
    register_media_on_document(doc, media, max_width=640, dark=dark, cache_dir=cache_dir)
    doc.setHtml(html_str)
    register_media_on_document(doc, media, max_width=640, dark=dark, cache_dir=cache_dir)
    doc.setPageSize(QSizeF(logical_w, logical_h))
    page_count = max(1, doc.pageCount())

    title_font = QFont("Segoe UI", max(9, int(round(clamped_dpi * 0.055))), QFont.Weight.Bold)
    sub_font = QFont("Segoe UI", max(7, int(round(clamped_dpi * 0.042))))
    foot_font = QFont("Segoe UI", max(7, int(round(clamped_dpi * 0.04))))

    images: list[QImage] = []
    for p in range(page_count):
        img = QImage(page_w, page_h, QImage.Format.Format_ARGB32)
        img.fill(QColor(bg))

        painter = QPainter(img)
        try:
            painter.setRenderHints(
                QPainter.RenderHint.Antialiasing
                | QPainter.RenderHint.TextAntialiasing
                | QPainter.RenderHint.SmoothPixmapTransform
            )

            # Header
            painter.setFont(title_font)
            painter.setPen(QColor(accent))
            fm_title = QFontMetrics(title_font)
            elided_title = fm_title.elidedText(
                title.strip() or "Bài giảng Giáo sư AI",
                Qt.TextElideMode.ElideRight,
                content_w_px,
            )
            title_y = int(round(clamped_dpi * 0.14))
            painter.drawText(
                QRectF(margin_x, title_y, content_w_px, fm_title.height() + 4),
                int(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter),
                elided_title,
            )

            if subtitle.strip():
                painter.setFont(sub_font)
                painter.setPen(QColor(muted))
                fm_sub = QFontMetrics(sub_font)
                elided_sub = fm_sub.elidedText(
                    subtitle.strip(),
                    Qt.TextElideMode.ElideRight,
                    content_w_px,
                )
                painter.drawText(
                    QRectF(margin_x, title_y + fm_title.height() + 4, content_w_px, fm_sub.height() + 4),
                    int(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter),
                    elided_sub,
                )

            painter.setPen(QPen(QColor(accent), max(1.0, clamped_dpi * 0.008)))
            div_y = header_h - 10
            painter.drawLine(margin_x, div_y, page_w - margin_x, div_y)

            # Rendered HTML document page strip
            painter.save()
            painter.translate(margin_x, header_h)
            painter.scale(scale, scale)
            painter.setClipRect(QRectF(0.0, 0.0, logical_w, logical_h))
            painter.translate(0.0, -p * logical_h)
            doc.drawContents(painter, QRectF(0.0, p * logical_h, logical_w, logical_h))
            painter.restore()

            # Footer
            foot_line_y = page_h - footer_h + 8
            painter.setPen(QPen(QColor(line_col), 1.0))
            painter.drawLine(margin_x, foot_line_y, page_w - margin_x, foot_line_y)

            painter.setFont(foot_font)
            painter.setPen(QColor(fg if dark else muted))
            foot_rect = QRectF(margin_x, foot_line_y + 4, content_w_px, footer_h - 16)
            painter.drawText(
                foot_rect,
                int(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter),
                "StudyMap Studio • Giáo sư AI",
            )
            painter.drawText(
                foot_rect,
                int(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter),
                f"Trang {p + 1}/{page_count}",
            )
        finally:
            painter.end()

        images.append(img)

    return images


def export_professor_lecture_pdf(
    markdown_text: str,
    dest_path: Path,
    *,
    title: str,
    subtitle: str = "",
    dark: bool = False,
    dpi: int = 200,
    cache_dir: Path | None = None,
) -> tuple[Path, int]:
    """Export an AI Professor lecture by rendering pages to images and assembling an A4 PDF."""
    dest = Path(dest_path)
    dest.parent.mkdir(parents=True, exist_ok=True)
    images = render_lecture_page_images(
        markdown_text,
        title=title,
        subtitle=subtitle,
        dark=dark,
        dpi=dpi,
        cache_dir=cache_dir,
    )

    tmp_path = dest.with_name(f".tmp_{os.getpid()}_{uuid.uuid4().hex[:6]}.pdf")
    pdf = fitz.open()
    try:
        for img in images:
            buf = QBuffer()
            buf.open(QIODevice.OpenModeFlag.WriteOnly)
            try:
                ok = img.save(buf, "PNG")
                png_bytes = bytes(buf.data()) if ok else b""
            finally:
                buf.close()
            if not png_bytes:
                raise RuntimeError("Không thể mã hóa trang bài giảng thành ảnh PNG.")
            page = pdf.new_page(width=_A4_WIDTH_PT, height=_A4_HEIGHT_PT)
            page.insert_image(page.rect, stream=png_bytes)

        pdf.save(str(tmp_path), deflate=True)
    finally:
        pdf.close()

    os.replace(tmp_path, dest)
    return dest, len(images)
