"""JSON cleaning, structural repair, and strict Schema v1.0 validation for AI outputs."""

from __future__ import annotations

import json
import re
import uuid
from dataclasses import dataclass, field

from pydantic import ValidationError as PydanticValidationError

from study_map_studio.ai_prompt.schemas import MindmapDocumentSchema, validate_mindmap_json

_FENCE_RE = re.compile(r"^\s*```(?:json)?\s*|\s*```\s*$", re.IGNORECASE)
_TRAILING_COMMA_RE = re.compile(r",\s*([\]}])")


@dataclass(slots=True)
class ValidationReport:
    is_valid: bool
    document: MindmapDocumentSchema | None = None
    node_count: int = 0
    max_depth: int = 0
    warnings: list[str] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)
    cleaned_json: str = ""


def strip_markdown_and_extract_json(raw_text: str) -> str:
    """Remove accidental markdown code fences and surrounding prose around JSON object."""
    text = raw_text.strip()
    text = text.replace("\u201c", '"').replace("\u201d", '"')
    text = _FENCE_RE.sub("", text).strip()
    first = text.find("{")
    last = text.rfind("}")
    if first != -1 and last > first:
        text = text[first : last + 1]
    text = _TRAILING_COMMA_RE.sub(r"\1", text)
    return text


def repair_and_validate_mindmap_json(
    raw_text: str,
    *,
    auto_repair_ids: bool = False,
    max_depth: int | None = 8,
    max_nodes: int | None = 450,
) -> ValidationReport:
    """Validate raw AI JSON text against StudyMap Studio JSON Schema v1.0."""
    if not raw_text or not raw_text.strip():
        return ValidationReport(is_valid=False, errors=["Nội dung JSON đang trống."])

    cleaned = strip_markdown_and_extract_json(raw_text)
    warnings: list[str] = []
    if cleaned != raw_text.strip():
        warnings.append("Đã tự động loại bỏ Markdown code fence hoặc ký tự thừa quanh JSON.")

    try:
        parsed = json.loads(cleaned)
    except json.JSONDecodeError as exc:
        return ValidationReport(
            is_valid=False,
            errors=[f"Lỗi cú pháp JSON tại dòng {exc.lineno}, cột {exc.colno}: {exc.msg}"],
            cleaned_json=cleaned,
        )

    if not isinstance(parsed, dict):
        return ValidationReport(
            is_valid=False,
            errors=["JSON gốc phải là một đối tượng (object) chứa trường 'root'."],
            cleaned_json=cleaned,
        )

    # Optional structural auto-repair for common minor AI omissions
    if auto_repair_ids:
        if "schema_version" not in parsed:
            parsed["schema_version"] = "1.0"
            warnings.append("Đã bổ sung schema_version='1.0'.")
        root = parsed.get("root")
        if isinstance(root, dict):
            if "title" not in parsed and root.get("title"):
                parsed["title"] = str(root["title"])
            seen: set[str] = set()
            stack = [root]
            while stack:
                nd = stack.pop()
                if not isinstance(nd, dict):
                    continue
                nid = str(nd.get("id", "")).strip()
                if not nid or nid in seen:
                    nd["id"] = f"node_{uuid.uuid4().hex[:8]}"
                    warnings.append(f"Đã cấp lại ID duy nhất cho node '{nd.get('title', '')}'.")
                seen.add(str(nd["id"]))
                if "children" not in nd or not isinstance(nd["children"], list):
                    nd["children"] = []
                stack.extend(nd["children"])
        cleaned = json.dumps(parsed, ensure_ascii=False, indent=2)

    try:
        doc = validate_mindmap_json(cleaned, max_depth=max_depth, max_nodes=max_nodes)
    except (PydanticValidationError, ValueError) as exc:
        return ValidationReport(
            is_valid=False,
            warnings=warnings,
            errors=[str(exc)],
            cleaned_json=cleaned,
        )

    node_count, depth = doc.count_nodes_and_depth()
    return ValidationReport(
        is_valid=True,
        document=doc,
        node_count=node_count,
        max_depth=depth,
        warnings=warnings,
        cleaned_json=doc.model_dump_json(indent=2),
    )
