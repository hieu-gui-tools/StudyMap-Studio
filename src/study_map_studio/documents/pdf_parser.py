"""PDF document parser and page rasterizer powered by PyMuPDF."""

from __future__ import annotations

from pathlib import Path

import pymupdf

from study_map_studio.documents.models import ExtractedDocument, ExtractedPage


def parse_pdf(file_path: Path) -> ExtractedDocument:
    doc = pymupdf.open(str(file_path))
    try:
        toc = doc.get_toc() or []
        page_chapters: dict[int, str] = {}
        for item in toc:
            if len(item) >= 3:
                _level, title, page_num = item[0], str(item[1]).strip(), int(item[2])
                if page_num >= 1 and page_num not in page_chapters:
                    page_chapters[page_num] = title

        pages: list[ExtractedPage] = []
        current_chapter = ""
        for idx in range(len(doc)):
            page_num = idx + 1
            if page_num in page_chapters:
                current_chapter = page_chapters[page_num]
            text = doc[idx].get_text("text") or ""
            pages.append(
                ExtractedPage(
                    page_number=page_num,
                    chapter_title=current_chapter,
                    text_content=text.strip(),
                )
            )
        meta_title = (doc.metadata or {}).get("title") or file_path.stem
        return ExtractedDocument(
            title=str(meta_title).strip() or file_path.stem,
            file_type="pdf",
            pages=pages,
            page_count=len(pages),
        )
    finally:
        doc.close()


def render_pdf_page_png(file_path: Path, page_number: int, zoom: float = 1.6) -> bytes:
    """Render a 1-based PDF page to PNG bytes for the built-in PDF Viewer."""
    doc = pymupdf.open(str(file_path))
    try:
        idx = max(0, min(len(doc) - 1, page_number - 1))
        page = doc[idx]
        pix = page.get_pixmap(matrix=pymupdf.Matrix(zoom, zoom), alpha=False)
        return pix.tobytes("png")
    finally:
        doc.close()
