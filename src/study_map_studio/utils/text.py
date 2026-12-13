"""Text normalization and bulk question parsing utilities."""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass


def normalize_vi_search(text: str | None) -> str:
    """Normalize Vietnamese text for diacritic-insensitive search."""
    if not text:
        return ""
    replaced = text.replace("đ", "d").replace("Đ", "D")
    nfd = unicodedata.normalize("NFD", replaced)
    stripped = "".join(ch for ch in nfd if unicodedata.category(ch) != "Mn")
    return " ".join(stripped.lower().split())


@dataclass(slots=True)
class ParsedQuestionItem:
    question_number: str
    title: str
    content: str


_PREFIX_RE = re.compile(
    r"^\s*(?:(?P<label>Câu(?:\s+hỏi)?|Question|Bài|Q)\s*(?P<num>\d+)\s*[:.\-)\]]?\s*|"
    r"(?P<num_only>\d+)\s*[.)\]:\-]\s+|"
    r"[-•*]\s+)",
    re.IGNORECASE,
)


def parse_bulk_questions(raw_text: str, start_index: int = 1) -> list[ParsedQuestionItem]:
    """Parse pasted lines of questions, auto-detecting numbering where present."""
    items: list[ParsedQuestionItem] = []
    if not raw_text:
        return items

    lines = [line.strip() for line in raw_text.splitlines() if line.strip()]
    counter = start_index
    for line in lines:
        match = _PREFIX_RE.match(line)
        detected_num: str | None = None
        clean_text = line
        if match:
            raw_num = match.group("num") or match.group("num_only")
            if raw_num:
                detected_num = f"Câu {int(raw_num):02d}"
            clean_text = line[match.end() :].strip()
        if not clean_text:
            clean_text = line

        q_num = detected_num or f"Câu {counter:02d}"
        title = clean_text if len(clean_text) <= 140 else clean_text[:137].rstrip() + "..."
        items.append(
            ParsedQuestionItem(
                question_number=q_num,
                title=title,
                content=clean_text,
            )
        )
        counter += 1
    return items
