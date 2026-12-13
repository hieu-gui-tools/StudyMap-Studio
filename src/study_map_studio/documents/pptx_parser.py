"""PPTX presentation parser using python-pptx."""

from __future__ import annotations

from pathlib import Path

from pptx import Presentation

from study_map_studio.documents.models import ExtractedDocument, ExtractedPage


def parse_pptx(file_path: Path) -> ExtractedDocument:
    prs = Presentation(str(file_path))
    pages: list[ExtractedPage] = []

    for idx, slide in enumerate(prs.slides, start=1):
        slide_title = ""
        lines: list[str] = []
        if slide.shapes.title and slide.shapes.title.text:
            slide_title = slide.shapes.title.text.strip()

        for shape in slide.shapes:
            if shape.has_text_frame:
                for para in shape.text_frame.paragraphs:
                    txt = para.text.strip()
                    if txt and txt not in lines:
                        lines.append(txt)
            elif shape.has_table:
                for row in shape.table.rows:
                    cells = [c.text.strip() for c in row.cells]
                    if any(cells):
                        lines.append(" | ".join(cells))

        if slide.has_notes_slide and slide.notes_slide.notes_text_frame:
            notes = slide.notes_slide.notes_text_frame.text.strip()
            if notes:
                lines.append(f"[Ghi chú slide]: {notes}")

        pages.append(
            ExtractedPage(
                page_number=idx,
                chapter_title=slide_title or f"Slide {idx}",
                text_content="\n".join(lines).strip(),
            )
        )

    if not pages:
        pages.append(ExtractedPage(page_number=1, chapter_title=file_path.stem, text_content=""))

    return ExtractedDocument(
        title=file_path.stem,
        file_type="pptx",
        pages=pages,
        page_count=len(pages),
    )
