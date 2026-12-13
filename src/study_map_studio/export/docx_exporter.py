"""Professional Word (.docx) Exporter for Mindmaps and full Outline Sets."""

from __future__ import annotations

import io
from pathlib import Path

from docx import Document as DocxDocument
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Inches, Pt, RGBColor
from PySide6.QtCore import QBuffer, QIODevice

from study_map_studio.export.models import ExportOptions
from study_map_studio.export.scene_renderer import build_export_scene, render_scene_to_qimage
from study_map_studio.services.mindmap_service import MindmapAggregate


def _add_page_number_to_footer(section) -> None:
    footer = section.footer
    p = footer.paragraphs[0]
    p.alignment = 2  # right
    run_pre = p.add_run("StudyMap Studio  |  Trang ")
    run_pre.font.size = Pt(9)
    run_pre.font.color.rgb = RGBColor(100, 116, 139)

    fld = OxmlElement("w:fldSimple")
    fld.set(qn("w:instr"), "PAGE")
    p._p.append(fld)


def _qimage_to_png_stream(image) -> io.BytesIO:
    buf = QBuffer()
    buf.open(QIODevice.OpenModeFlag.WriteOnly)
    image.save(buf, "PNG")
    raw = bytes(buf.data())
    buf.close()
    return io.BytesIO(raw)


def _write_mindmap_block_to_docx(
    doc: DocxDocument,
    agg: MindmapAggregate,
    options: ExportOptions,
    *,
    question_heading: str = "",
) -> None:
    if question_heading:
        doc.add_heading(question_heading, level=1)
    elif options.include_title:
        doc.add_heading(agg.title, level=1)

    if agg.description:
        p = doc.add_paragraph(agg.description)
        p.runs[0].italic = True

    # Embed crisp Mindmap image
    scene, rect = build_export_scene(agg, options)
    img = render_scene_to_qimage(scene, rect, options)
    stream = _qimage_to_png_stream(img)
    pic_para = doc.add_paragraph()
    pic_para.alignment = 1
    pic_para.add_run().add_picture(stream, width=Inches(6.3))

    # Editable hierarchical outline in Word
    doc.add_heading("Dàn ý chi tiết (Có thể chỉnh sửa)", level=2)
    children_map: dict[str | None, list] = {}
    for nd in agg.nodes.values():
        children_map.setdefault(nd.parent_id, []).append(nd)
    for lst in children_map.values():
        lst.sort(key=lambda x: x.sort_order)

    def write_node(nid: str, level: int) -> None:
        nd = agg.nodes[nid]
        if nid != agg.root_node_id:
            p = doc.add_paragraph(style="List Bullet" if level >= 2 else None)
            p.paragraph_format.left_indent = Inches(min(2.4, max(0.0, (level - 1) * 0.28)))
            run_t = p.add_run(f"{nd.icon} {nd.title}".strip() if nd.icon else nd.title)
            run_t.bold = True
            if nd.summary.strip():
                p.add_run(f": {nd.summary.strip()}")
            if nd.detail.strip():
                dp = doc.add_paragraph()
                dp.paragraph_format.left_indent = Inches(min(2.6, max(0.2, level * 0.28)))
                r_det = dp.add_run(nd.detail.strip())
                r_det.font.size = Pt(10)
            if nd.keywords:
                kp = doc.add_paragraph()
                kp.paragraph_format.left_indent = Inches(min(2.6, max(0.2, level * 0.28)))
                r_kw = kp.add_run("Từ khóa: " + ", ".join(nd.keywords))
                r_kw.italic = True
                r_kw.font.size = Pt(9.5)
                r_kw.font.color.rgb = RGBColor(71, 85, 105)
        for ch in children_map.get(nid, []):
            write_node(ch.id, level + 1)

    if agg.root_node_id in agg.nodes:
        write_node(agg.root_node_id, 0)

    if options.include_sources and agg.sources:
        doc.add_heading("Tài liệu tham khảo", level=2)
        for src in agg.sources:
            line = src.source_title
            if src.page_ref:
                line += f" (Trang {src.page_ref})"
            if src.chapter_ref:
                line += f" — {src.chapter_ref}"
            doc.add_paragraph(line, style="List Bullet")


def export_mindmap_docx(
    agg: MindmapAggregate,
    dest_path: Path,
    options: ExportOptions,
) -> Path:
    dest = Path(dest_path)
    dest.parent.mkdir(parents=True, exist_ok=True)
    doc = DocxDocument()

    section = doc.sections[0]
    if options.include_subject_info and (options.subject_name or options.course_name):
        hdr = section.header.paragraphs[0]
        hdr.text = " — ".join(x for x in (options.subject_name, options.course_name, options.outline_title) if x)
    if options.include_page_numbers:
        _add_page_number_to_footer(section)

    if options.include_subject_info and options.subject_name:
        meta = doc.add_paragraph()
        r = meta.add_run(f"Môn học: {options.subject_name}")
        r.bold = True
        r.font.color.rgb = RGBColor(11, 110, 140)

    _write_mindmap_block_to_docx(doc, agg, options)
    doc.save(str(dest))
    return dest


def export_outline_set_docx(
    outline_title: str,
    subject_name: str,
    questions_with_mindmaps: list[tuple[str, MindmapAggregate | None]],
    dest_path: Path,
    options: ExportOptions,
) -> Path:
    """Export an entire Outline Set (multiple questions + Mindmaps) into one Word document."""
    dest = Path(dest_path)
    dest.parent.mkdir(parents=True, exist_ok=True)
    doc = DocxDocument()

    section = doc.sections[0]
    section.header.paragraphs[0].text = f"{subject_name} — {outline_title}".strip(" —")
    _add_page_number_to_footer(section)

    doc.add_heading(outline_title, level=0)
    if subject_name:
        doc.add_paragraph(f"Môn học: {subject_name}")
    doc.add_paragraph(f"Tổng số câu hỏi: {len(questions_with_mindmaps)}")

    for idx, (q_label, agg) in enumerate(questions_with_mindmaps):
        if idx > 0 and options.page_break_per_question:
            doc.add_page_break()
        if agg is not None:
            _write_mindmap_block_to_docx(doc, agg, options, question_heading=q_label)
        else:
            doc.add_heading(q_label, level=1)
            doc.add_paragraph("(Câu hỏi này chưa có Mindmap đính kèm.)")

    doc.save(str(dest))
    return dest
