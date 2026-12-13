"""Unit & integration tests for Phase 3 PNG, SVG, multi-page PDF, and Word DOCX exports."""

from __future__ import annotations

import json
from pathlib import Path

import pymupdf
import pytest
from docx import Document as DocxDocument
from PIL import Image

from study_map_studio.ai_prompt.schemas import MindmapDocumentSchema
from study_map_studio.core.exceptions import ValidationError
from study_map_studio.export.models import ExportOptions
from study_map_studio.mindmap.models import NodeData, ViewStateData
from study_map_studio.ui.context import AppContext


def test_export_png_svg_multipage_pdf_and_docx(
    qapp, app_ctx: AppContext, tmp_path: Path
) -> None:
    outline_id = app_ctx.demo_service.seed_physiology_demo(app_ctx.workspace_id)
    rows, _ = app_ctx.outline_service.get_outline_questions(outline_id)
    mm_id = rows[0].mindmap_id
    assert mm_id is not None

    # 1. PNG Export
    png_path = tmp_path / "exports" / "mindmap.png"
    app_ctx.export_service.export_mindmap(
        mm_id, png_path, ExportOptions(export_format="png", scope="all", dpi=180)
    )
    assert png_path.is_file() and png_path.stat().st_size > 1000
    with Image.open(png_path) as im:
        assert im.width > 200 and im.height > 150

    # 2. SVG Export
    svg_path = tmp_path / "exports" / "mindmap.svg"
    app_ctx.export_service.export_mindmap(
        mm_id, svg_path, ExportOptions(export_format="svg", scope="all")
    )
    svg_txt = svg_path.read_text(encoding="utf-8")
    assert "<svg" in svg_txt and "</svg>" in svg_txt

    # 3. PDF Export (Split by Main Branch -> multiple pages!)
    pdf_path = tmp_path / "exports" / "mindmap_split.pdf"
    app_ctx.export_service.export_mindmap(
        mm_id,
        pdf_path,
        ExportOptions(
            export_format="pdf",
            scope="all",
            page_size="A4_LANDSCAPE",
            split_by_main_branch=True,
        ),
    )
    assert pdf_path.is_file() and pdf_path.stat().st_size > 2000
    pdf_doc = pymupdf.open(str(pdf_path))
    try:
        # Root overview + 3 main branches = 4 pages
        assert len(pdf_doc) >= 4
        # Verify pages have rendered visual ink (non-uniform pixels)
        for p_idx in range(len(pdf_doc)):
            pix = pdf_doc[p_idx].get_pixmap(dpi=72)
            non_white = sum(1 for b in pix.samples[::19] if b < 250)
            assert non_white > 1000
    finally:
        pdf_doc.close()

    # 4. Word DOCX Export (Mindmap + Editable Outline + Embedded PNG)
    docx_path = tmp_path / "exports" / "mindmap.docx"
    app_ctx.export_service.export_mindmap(
        mm_id, docx_path, ExportOptions(export_format="docx", scope="all")
    )
    assert docx_path.is_file()
    doc = DocxDocument(str(docx_path))
    assert len(doc.inline_shapes) >= 1
    full_text = "\n".join(p.text for p in doc.paragraphs)
    assert "Dàn ý chi tiết" in full_text
    assert "Cơ chế hít vào" in full_text

    # 5. Full Outline Set Word DOCX Export (20 questions)
    outline_docx = tmp_path / "exports" / "full_outline.docx"
    app_ctx.export_service.export_outline_docx(
        outline_id, outline_docx, ExportOptions(export_format="docx", page_break_per_question=True)
    )
    assert outline_docx.is_file()
    out_doc = DocxDocument(str(outline_docx))
    assert len(out_doc.inline_shapes) >= 1
    out_txt = "\n".join(p.text for p in out_doc.paragraphs)
    assert "Câu 20" in out_txt

    history = app_ctx.export_service.list_history()
    assert len(history) == 5

    # 6. JSON Schema v1.0 Export (for StudyMap Android import)
    json_path = tmp_path / "exports" / "mindmap.json"
    app_ctx.export_service.export_mindmap(
        mm_id, json_path, ExportOptions(export_format="json", scope="all")
    )
    assert json_path.is_file()
    raw_json = json_path.read_text(encoding="utf-8")
    assert '"schema_version": "1.0"' in raw_json
    assert "Cơ chế hít vào" in raw_json

    # 7. Full Outline Set JSON Bundle Export (for StudyMap Android batch import)
    bundle_path = tmp_path / "exports" / "outline_bundle.json"
    res1 = app_ctx.export_service.export_outline_json(outline_id, bundle_path)
    assert res1.exported_count == 1
    assert res1.skipped_count == 19
    assert res1.total_questions == 20
    bundle_data = json.loads(bundle_path.read_text(encoding="utf-8"))
    assert bundle_data["schema_version"] == "1.0"
    assert bundle_data["bundle_type"] == "outline_set"
    assert bundle_data["subject"] == "Sinh lý học"
    assert bundle_data["total_questions"] == 20
    assert len(bundle_data["lessons"]) == 1
    MindmapDocumentSchema.model_validate(bundle_data["lessons"][0])

    # Add second Mindmap on Question 02 -> exports 2 lessons in question order
    mm2 = app_ctx.mindmap_service.create_mindmap(
        app_ctx.workspace_id, "Câu 02. Trao đổi khí", question_id=rows[1].id
    )
    agg2 = app_ctx.mindmap_service.load_mindmap(mm2.id)
    nodes2 = dict(agg2.nodes)
    nodes2["q2_c1"] = NodeData(
        id="q2_c1",
        parent_id=agg2.root_node_id,
        title="Định luật Fick",
        summary="Tốc độ khuếch tán qua màng",
        sort_order=0,
        depth=1,
    )
    app_ctx.mindmap_service.save_mindmap_state(
        mm2.id, nodes2, agg2.root_node_id, ViewStateData(expanded_ids={agg2.root_node_id})
    )

    bundle_path2 = tmp_path / "exports" / "outline_bundle_2.json"
    res2 = app_ctx.export_service.export_outline_json(outline_id, bundle_path2)
    assert res2.exported_count == 2
    assert res2.skipped_count == 18
    bundle_data2 = json.loads(bundle_path2.read_text(encoding="utf-8"))
    assert [x["question_number"] for x in bundle_data2["lessons"]] == ["Câu 01", "Câu 02"]
    for lesson in bundle_data2["lessons"]:
        MindmapDocumentSchema.model_validate(lesson)

    # include_empty_questions=True exports all 20 questions
    bundle_all = tmp_path / "exports" / "outline_bundle_all.json"
    res_all = app_ctx.export_service.export_outline_json(
        outline_id, bundle_all, include_empty_questions=True
    )
    assert res_all.exported_count == 20
    assert res_all.skipped_count == 0
    assert len(json.loads(bundle_all.read_text(encoding="utf-8"))["lessons"]) == 20

    # Outline without Mindmaps raises ValidationError unless include_empty_questions=True
    subj_empty = app_ctx.subject_service.create_subject(app_ctx.workspace_id, "Môn trống")
    out_empty = app_ctx.outline_service.create_outline(subj_empty.id, "Đề cương chưa có MM")
    qs_empty = app_ctx.outline_service.bulk_add_questions(out_empty.id, "Câu 01: Chưa có Mindmap")
    app_ctx.outline_service.update_question(qs_empty[0].id, is_favorite=True)
    with pytest.raises(ValidationError):
        app_ctx.export_service.export_outline_json(out_empty.id, tmp_path / "exports" / "none.json")

    res_empty_ok = app_ctx.export_service.export_outline_json(
        out_empty.id, tmp_path / "exports" / "starter.json", include_empty_questions=True
    )
    assert res_empty_ok.exported_count == 1
    starter_data = json.loads((tmp_path / "exports" / "starter.json").read_text(encoding="utf-8"))
    assert starter_data["lessons"][0]["order_index"] == 1
    assert starter_data["lessons"][0]["is_favorite"] is True
    history_after = app_ctx.export_service.list_history()
    assert any(h.export_format == "JSON" and h.scope == "outline_set" for h in history_after)
