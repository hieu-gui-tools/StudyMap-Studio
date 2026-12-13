"""Unit tests for Vietnamese normalization, 20-question bulk parsing & JSON Schema v1.0."""

from __future__ import annotations

import json

import pytest
from pydantic import ValidationError

from study_map_studio.ai_prompt.schemas import validate_mindmap_json
from study_map_studio.utils.text import normalize_vi_search, parse_bulk_questions


def test_vietnamese_diacritic_insensitive_search() -> None:
    assert normalize_vi_search("Sinh lý hô hấp — Phế nang") == "sinh ly ho hap — phe nang"
    assert "thong khi phoi" in normalize_vi_search("Cơ chế thông khí phổi và điều hòa")
    assert "dieu hoa" in normalize_vi_search("Điều hòa hô hấp")


def test_bulk_question_parser_20_questions() -> None:
    lines = [f"Câu {i:02d}: Nội dung câu hỏi số {i}." for i in range(1, 21)]
    parsed = parse_bulk_questions("\n".join(lines), start_index=1)
    assert len(parsed) == 20
    assert parsed[0].question_number == "Câu 01"
    assert parsed[0].title == "Nội dung câu hỏi số 1."
    assert parsed[19].question_number == "Câu 20"

    # Mixed prefixes without explicit numbering
    raw2 = "1. Hít vào bình thường\n- Thở ra gắng sức\nVai trò surfactant"
    parsed2 = parse_bulk_questions(raw2, start_index=5)
    assert len(parsed2) == 3
    assert parsed2[0].question_number == "Câu 01"
    assert parsed2[1].question_number == "Câu 06"
    assert parsed2[2].question_number == "Câu 07"


def test_mindmap_json_schema_validation() -> None:
    valid_payload = {
        "schema_version": "1.0",
        "title": "Sinh lý hô hấp",
        "description": "Đề cương ôn thi",
        "root": {
            "id": "root",
            "title": "Sinh lý hô hấp",
            "summary": "Tổng quan",
            "children": [
                {
                    "id": "n1",
                    "title": "Thông khí phổi",
                    "children": [{"id": "n2", "title": "Hít vào", "children": []}],
                }
            ],
        },
    }
    doc = validate_mindmap_json(json.dumps(valid_payload, ensure_ascii=False))
    count, depth = doc.count_nodes_and_depth()
    assert count == 3
    assert depth == 2

    # Duplicate ID must fail
    dup_payload = json.loads(json.dumps(valid_payload))
    dup_payload["root"]["children"][0]["children"][0]["id"] = "n1"
    with pytest.raises(ValidationError):
        validate_mindmap_json(json.dumps(dup_payload))

    # Empty title must fail
    empty_title = json.loads(json.dumps(valid_payload))
    empty_title["root"]["children"][0]["title"] = "   "
    with pytest.raises(ValidationError):
        validate_mindmap_json(json.dumps(empty_title))
