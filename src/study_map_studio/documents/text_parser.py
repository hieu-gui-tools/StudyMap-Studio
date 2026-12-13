"""TXT, Markdown, and XLSX document parsers."""

from __future__ import annotations

from pathlib import Path

from openpyxl import load_workbook

from study_map_studio.documents.models import ExtractedDocument, ExtractedPage


def parse_text_or_markdown(file_path: Path) -> ExtractedDocument:
    raw = file_path.read_text(encoding="utf-8", errors="replace")
    ext = file_path.suffix.lower().lstrip(".") or "txt"
    pages: list[ExtractedPage] = []

    cur_title = file_path.stem
    cur_buf: list[str] = []
    page_num = 1

    def flush() -> None:
        nonlocal page_num, cur_buf
        txt = "\n".join(cur_buf).strip()
        if txt:
            pages.append(
                ExtractedPage(page_number=page_num, chapter_title=cur_title, text_content=txt)
            )
            page_num += 1
        cur_buf = []

    for line in raw.splitlines():
        stripped = line.strip()
        if ext == "md" and stripped.startswith("# ") and cur_buf:
            flush()
            cur_title = stripped.lstrip("# ").strip()
        cur_buf.append(line)
        if sum(len(x) for x in cur_buf) >= 2600:
            flush()

    flush()
    if not pages:
        pages.append(ExtractedPage(page_number=1, chapter_title=file_path.stem, text_content=""))

    return ExtractedDocument(
        title=file_path.stem,
        file_type=ext,
        pages=pages,
        page_count=len(pages),
    )


def parse_xlsx(file_path: Path) -> ExtractedDocument:
    wb = load_workbook(str(file_path), read_only=True, data_only=True)
    try:
        pages: list[ExtractedPage] = []
        for idx, sheet_name in enumerate(wb.sheetnames, start=1):
            ws = wb[sheet_name]
            lines: list[str] = []
            for row in ws.iter_rows(values_only=True):
                vals = [str(cell).strip() if cell is not None else "" for cell in row]
                if any(vals):
                    lines.append(" | ".join(vals))
            pages.append(
                ExtractedPage(
                    page_number=idx,
                    chapter_title=sheet_name,
                    text_content="\n".join(lines).strip(),
                )
            )
        if not pages:
            pages.append(
                ExtractedPage(page_number=1, chapter_title=file_path.stem, text_content="")
            )
        return ExtractedDocument(
            title=file_path.stem,
            file_type="xlsx",
            pages=pages,
            page_count=len(pages),
        )
    finally:
        wb.close()
