"""Pydantic v2 schema validation for StudyMap Studio Mindmap JSON Schema v1.0."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field, field_validator, model_validator


class SourceRefSchema(BaseModel):
    title: str = Field(min_length=1)
    page: str | int | None = None
    chapter: str | None = None
    excerpt: str | None = None


class MindmapNodeSchema(BaseModel):
    id: str = Field(min_length=1)
    title: str = Field(min_length=1)
    summary: str = ""
    detail: str = ""
    keywords: list[str] = Field(default_factory=list)
    source_refs: list[str | SourceRefSchema] = Field(default_factory=list)
    notes: str = ""
    color: str | None = None
    icon: str | None = None
    children: list[MindmapNodeSchema] = Field(default_factory=list)

    @field_validator("id", "title")
    @classmethod
    def _strip_non_empty(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Trường id và title không được để trống.")
        return cleaned


MindmapNodeSchema.model_rebuild()


class MindmapDocumentSchema(BaseModel):
    schema_version: Literal["1.0"] = "1.0"
    title: str = Field(min_length=1)
    description: str = ""
    word_bank: list[str] = Field(default_factory=list)
    ai_explanations: dict[str, dict[str, Any]] = Field(default_factory=dict)
    root: MindmapNodeSchema

    @field_validator("word_bank")
    @classmethod
    def _clean_word_bank(cls, value: list[str]) -> list[str]:
        cleaned: list[str] = []
        seen: set[str] = set()
        for raw in value:
            s = str(raw).strip()
            k = s.casefold()
            if s and k not in seen:
                seen.add(k)
                cleaned.append(s)
        return cleaned

    @field_validator("title")
    @classmethod
    def _validate_title(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Tiêu đề Mindmap không được để trống.")
        return cleaned

    @model_validator(mode="after")
    def _validate_unique_ids(self) -> MindmapDocumentSchema:
        seen: set[str] = set()
        stack = [self.root]
        while stack:
            node = stack.pop()
            if node.id in seen:
                raise ValueError(f"Phát hiện ID node bị trùng lặp: '{node.id}'")
            seen.add(node.id)
            stack.extend(node.children)
        return self

    def count_nodes_and_depth(self) -> tuple[int, int]:
        total = 0
        max_depth = 0
        stack: list[tuple[MindmapNodeSchema, int]] = [(self.root, 0)]
        while stack:
            node, depth = stack.pop()
            total += 1
            if depth > max_depth:
                max_depth = depth
            for child in node.children:
                stack.append((child, depth + 1))
        return total, max_depth


def validate_mindmap_json(
    raw_json: str,
    *,
    max_depth: int | None = None,
    max_nodes: int | None = None,
) -> MindmapDocumentSchema:
    """Parse and strictly validate a StudyMap Studio JSON v1.0 payload."""
    doc = MindmapDocumentSchema.model_validate_json(raw_json)
    node_count, depth = doc.count_nodes_and_depth()
    if max_depth is not None and depth > max_depth:
        raise ValueError(f"Độ sâu Mindmap ({depth}) vượt quá giới hạn cho phép ({max_depth}).")
    if max_nodes is not None and node_count > max_nodes:
        raise ValueError(f"Tổng số node ({node_count}) vượt quá giới hạn cho phép ({max_nodes}).")
    return doc
