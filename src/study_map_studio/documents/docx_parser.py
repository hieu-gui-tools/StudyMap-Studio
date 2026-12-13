"""DOCX document parser using python-docx."""

from __future__ import annotations

from pathlib import Path

from docx import Document as DocxDocument

from study_map_studio.documents.models import ExtractedDocument, ExtractedPage


def parse_docx(file_path: Path) -> ExtractedDocument:
    doc = DocxDocument(str(file_path))
    sections: list[ExtractedPage] = []
    cur_chapter = file_path.stem
    cur_lines: list[str] = []
    page_num = 1

    def flush_section() -> None:
        nonlocal page_num, cur_lines
        text = "\n".join(line for line in cur_lines if line.strip()).strip()
        if text:
            sections.append(
                ExtractedPage(
                    page_number=page_num,
                    chapter_title=cur_chapter,
                    text_content=text,
                )
            )
            page_num += 1
        cur_lines = []

    for para in doc.paragraphs:
        txt = para.text.strip()
        if not txt:
            continue
        style_name = (para.style.name or "").lower() if para.style else ""
        if style_name.startswith("heading 1") or style_name.startswith("title"):
            flush_section()
            cur_chapter = txt
            cur_lines.append(txt)
        else:
            cur_lines.append(txt)
            if len("\n".join(cur_lines)) >= 2400:
                flush_section()

    for tbl in doc.tables:
        rows_txt = []
        for row in tbl.rows:
            cells = [c.text.strip().replace("\n", " ") for c in row.cells]
            if any(cells):
                rows_txt.append(" | ".join(cells))
        if rows_txt:
            cur_lines.append("\n".join(rows_txt))

    flush_section()
    if not sections:
        sections.append(ExtractedPage(page_number=1, chapter_title=file_path.stem, text_content=""))

    return ExtractedDocument(
        title=file_path.stem,
        file_type="docx",
        pages=sections,
        page_count=len(sections),
    )
