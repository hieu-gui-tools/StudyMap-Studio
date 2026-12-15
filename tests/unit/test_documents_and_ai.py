"""Unit tests for Phase 2 Document Parsers, AI Prompt Builder, JSON Repair & Import, and AI Providers."""

from __future__ import annotations

import json
from pathlib import Path

import httpx
import pymupdf
from docx import Document as DocxDocument
from openpyxl import Workbook
from pptx import Presentation

from study_map_studio.ai_prompt.import_service import MindmapImportService
from study_map_studio.ai_prompt.json_validator import repair_and_validate_mindmap_json
from study_map_studio.ai_prompt.prompt_builder import PromptBuilder, PromptConfig
from study_map_studio.ai_prompt.providers import (
    AIProviderConfig,
    build_provider_request,
    invoke_ai_provider,
)
from study_map_studio.documents.pdf_parser import render_pdf_page_png
from study_map_studio.ui.context import AppContext


def _create_sample_files(folder: Path) -> dict[str, Path]:
    folder.mkdir(parents=True, exist_ok=True)

    # 1. PDF
    pdf_path = folder / "sample_respiration.pdf"
    pdf = pymupdf.open()
    page = pdf.new_page()
    page.insert_text((72, 72), "Sinh ly ho hap: Thong khi phoi va trao doi khi.")
    pdf.save(str(pdf_path))
    pdf.close()

    # 2. DOCX
    docx_path = folder / "sample_outline.docx"
    d = DocxDocument()
    d.add_heading("Chuong 1: Sinh ly ho hap", level=1)
    d.add_paragraph("Cau 01: Trinh bay co che thong khi phoi.")
    d.add_paragraph("Cau 02: Trinh bay co che trao doi khi.")
    d.save(str(docx_path))

    # 3. PPTX
    pptx_path = folder / "sample_slides.pptx"
    prs = Presentation()
    slide = prs.slides.add_slide(prs.slide_layouts[1])
    slide.shapes.title.text = "Van chuyen khi trong mau"
    slide.placeholders[1].text = "Oxy gan voi Hemoglobin (98.5%)"
    prs.save(str(pptx_path))

    # 4. XLSX
    xlsx_path = folder / "sample_sheet.xlsx"
    wb = Workbook()
    ws = wb.active
    ws.title = "ThongSo"
    ws.append(["Chi so", "Gia tri"])
    ws.append(["Ap suat mang phoi", "-4 den -7 mmHg"])
    wb.save(str(xlsx_path))
    wb.close()

    # 5. Markdown
    md_path = folder / "sample_notes.md"
    md_path.write_text("# Surfactant\nGiam suc cang be mat phe nang.", encoding="utf-8")

    return {
        "pdf": pdf_path,
        "docx": docx_path,
        "pptx": pptx_path,
        "xlsx": xlsx_path,
        "md": md_path,
    }


def test_document_import_folder_search_bookmark_and_pdf_render(
    app_ctx: AppContext, tmp_path: Path
) -> None:
    sample_dir = tmp_path / "samples"
    files = _create_sample_files(sample_dir)

    imported = app_ctx.document_service.import_folder(app_ctx.workspace_id, sample_dir)
    assert len(imported) == 5

    pdf_doc = next(d for d in imported if d.file_type == "pdf")
    pages = app_ctx.document_service.get_document_pages(pdf_doc.id)
    assert len(pages) == 1
    assert "Thong khi phoi" in pages[0].text_content

    hits = app_ctx.document_service.search_within_document(pdf_doc.id, "trao doi khi")
    assert len(hits) == 1

    bm_state = app_ctx.document_service.toggle_page_bookmark(pages[0].id)
    assert bm_state is True

    png_bytes = render_pdf_page_png(Path(pdf_doc.stored_path), 1)
    assert png_bytes.startswith(b"\x89PNG")

    docx_txt = app_ctx.document_service.extract_text_from_external_file(files["docx"])
    assert "Cau 01" in docx_txt


def test_prompt_builder_json_validator_and_import_modes(app_ctx: AppContext) -> None:
    prompt = PromptBuilder.build(
        PromptConfig(
            topic_title="Sinh lý hô hấp",
            source_content="Thông khí phổi gồm hít vào và thở ra.",
            learning_style="clinical",
            depth="3",
            branch_count="3-5",
            content_density="balanced",
            include_word_bank=True,
        )
    )
    assert "Sinh lý hô hấp" in prompt
    assert "schema_version" in prompt
    assert "word_bank" in prompt

    raw_fenced = """```json
    {
      "schema_version": "1.0",
      "title": "Sinh lý hô hấp",
      "description": "Từ AI",
      "word_bank": ["thông khí phổi", "surfactant", "áp suất dương"],
      "root": {
        "id": "root",
        "title": "Sinh lý hô hấp",
        "summary": "Tổng quan",
        "children": [
          {"id": "dup1", "title": "Thông khí phổi", "summary": "Hít vào & thở ra", "children": []},
          {"id": "dup1", "title": "Trao đổi khí", "summary": "Khuếch tán", "children": []}
        ]
      }
    }
    ```"""
    strict_rep = repair_and_validate_mindmap_json(raw_fenced, auto_repair_ids=False)
    assert not strict_rep.is_valid

    repaired_rep = repair_and_validate_mindmap_json(raw_fenced, auto_repair_ids=True)
    assert repaired_rep.is_valid and repaired_rep.document is not None
    assert repaired_rep.node_count == 3
    assert repaired_rep.document.word_bank == ["thông khí phổi", "surfactant", "áp suất dương"]

    imp_svc = MindmapImportService(app_ctx.mindmap_service)
    mm_id = imp_svc.import_as_new(app_ctx.workspace_id, repaired_rep.document)
    agg1 = app_ctx.mindmap_service.load_mindmap(mm_id)
    assert len(agg1.nodes) == 3
    assert agg1.word_bank == ["thông khí phổi", "surfactant", "áp suất dương"]
    exported_doc = app_ctx.mindmap_service.export_schema_document(mm_id)
    assert exported_doc.word_bank == ["thông khí phổi", "surfactant", "áp suất dương"]

    # Merge a new branch
    merge_json = json.dumps(
        {
            "schema_version": "1.0",
            "title": "Sinh lý hô hấp",
            "root": {
                "id": "r2",
                "title": "Sinh lý hô hấp",
                "children": [
                    {"id": "n3", "title": "Điều hòa hô hấp", "summary": "Thần kinh & thể dịch", "children": []}
                ],
            },
        },
        ensure_ascii=False,
    )
    merge_doc = repair_and_validate_mindmap_json(merge_json).document
    assert merge_doc is not None
    diff = imp_svc.preview_diff(mm_id, merge_doc)
    assert "Điều hòa hô hấp" in diff.added_titles

    imp_svc.import_merge(mm_id, merge_doc)
    agg2 = app_ctx.mindmap_service.load_mindmap(mm_id)
    assert len(agg2.nodes) == 4

    # Replace creates safety snapshot before overwriting
    imp_svc.import_replace(mm_id, merge_doc)
    versions = app_ctx.mindmap_service.list_versions(mm_id)
    assert len(versions) >= 2


def test_optional_ai_providers_request_and_mocked_call() -> None:
    for provider in ("openai", "gemini", "claude", "ollama"):
        cfg = AIProviderConfig(provider=provider, api_key="test-key", model="test-model")
        url, _headers, body = build_provider_request(cfg, "Hello")
        assert url.startswith("http")
        assert body

    # Mock OpenAI response via httpx.MockTransport
    transport = httpx.MockTransport(
        lambda request: httpx.Response(
            200,
            json={"choices": [{"message": {"content": '{"ok": true}'}}]},
        )
    )
    with httpx.Client(transport=transport) as cli:
        cfg = AIProviderConfig(provider="openai", api_key="k", model="gpt-4o-mini")
        out = invoke_ai_provider(cfg, "Prompt", client=cli)
        assert out == '{"ok": true}'
