"""Dataclasses for extracted documents and pages."""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(slots=True)
class ExtractedPage:
    page_number: int
    chapter_title: str = ""
    text_content: str = ""


@dataclass(slots=True)
class ExtractedDocument:
    title: str
    file_type: str
    pages: list[ExtractedPage] = field(default_factory=list)
    page_count: int = 0
