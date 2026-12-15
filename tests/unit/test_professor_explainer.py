"""Unit tests for the AI Professor / Expert Deep-Understanding engine & persistence."""

from __future__ import annotations

from study_map_studio.learning.professor_explainer import (
    PROFESSOR_MODES,
    build_offline_understanding_guide,
    build_professor_prompt,
    render_professor_html,
    serialize_mindmap_for_professor,
)
from study_map_studio.mindmap.models import NodeData
from study_map_studio.ui.context import AppContext


def _build_sample_mindmap(app_ctx: AppContext) -> str:
    mm = app_ctx.mindmap_service.create_mindmap(app_ctx.workspace_id, "Sinh lý hô hấp")
    agg = app_ctx.mindmap_service.load_mindmap(mm.id)
    root_id = agg.root_node_id

    agg.nodes["b1"] = NodeData(
        id="b1",
        parent_id=root_id,
        title="Thông khí phổi",
        summary="Chênh lệch áp suất giữa khí quyển và phế nang tạo dòng khí",
        detail="Khi cơ hoành hạ xuống, thể tích lồng ngực tăng -> áp suất phế nang giảm theo định luật Boyle.",
        keywords=["Boyle", "cơ hoành", "áp suất âm"],
        sort_order=0,
        depth=1,
        node_type="branch",
    )
    agg.nodes["c1"] = NodeData(
        id="c1",
        parent_id="b1",
        title="Cơ chế hít vào",
        summary="Co cơ hoành và cơ liên sườn ngoài",
        detail="Là quá trình chủ động tiêu tốn năng lượng.",
        sort_order=0,
        depth=2,
        node_type="leaf",
    )
    agg.nodes["b2"] = NodeData(
        id="b2",
        parent_id=root_id,
        title="Trao đổi khí tại phổi",
        summary="Khuếch tán O2 và CO2 qua màng hô hấp theo bậc thang phân áp",
        keywords=["phân áp", "khuếch tán"],
        sort_order=1,
        depth=1,
        node_type="leaf",
    )
    app_ctx.mindmap_service.save_mindmap_state(
        mm.id,
        agg.nodes,
        root_id,
        agg.view_state,
    )
    return mm.id


def test_professor_prompt_and_offline_scaffold(app_ctx: AppContext) -> None:
    mm_id = _build_sample_mindmap(app_ctx)
    agg = app_ctx.mindmap_service.load_mindmap(mm_id)

    assert len(PROFESSOR_MODES) == 6
    full_tree = serialize_mindmap_for_professor(agg)
    assert "Thông khí phổi" in full_tree
    assert "định luật Boyle" in full_tree

    branch_only = serialize_mindmap_for_professor(agg, focus_node_id="b1")
    assert "Cơ chế hít vào" in branch_only
    assert "Trao đổi khí tại phổi" not in branch_only

    prompt = build_professor_prompt(
        agg,
        mode="deduce_without_rote",
        focus_node_id="b1",
        custom_question="Tại sao áp suất khoang màng phổi luôn âm?",
    )
    assert "GIÁO SƯ ĐẠI HỌC" in prompt
    assert "học vẹt" in prompt
    assert "Thông khí phổi" in prompt
    assert "Tại sao áp suất khoang màng phổi luôn âm?" in prompt

    scaffold = build_offline_understanding_guide(agg, mode="deep_mechanism")
    assert "Thông khí phổi" in scaffold
    assert "Trao đổi khí tại phổi" in scaffold
    assert "2 trụ cột" in scaffold


def test_render_professor_html_light_and_dark() -> None:
    md = (
        "# Bản chất gốc\n\n"
        "> Mẹo tư duy: **P tăng khi V giảm** (định luật `Boyle`).\n\n"
        "| Khâu | Cơ chế | Kết quả |\n"
        "|---|---|---|\n"
        "| Hít vào | Cơ hoành hạ | Áp suất *giảm* |\n\n"
        "- Bước 1: Co cơ\n"
        "- Bước 2: Khí vào\n\n"
        "```text\nP1 * V1 = P2 * V2\n```\n"
    )
    light_html = render_professor_html(md, dark=False)
    dark_html = render_professor_html(md, dark=True)

    assert "background:#FFFFFF" in light_html
    assert "background:#181B24" in dark_html
    assert "<table" in light_html and "<blockquote" in light_html
    assert "Boyle" in dark_html and "P1 * V1 = P2 * V2" in light_html


def test_professor_explanations_persist_alongside_word_bank(app_ctx: AppContext) -> None:
    mm_id = _build_sample_mindmap(app_ctx)

    app_ctx.mindmap_service.save_mindmap_word_bank(mm_id, ["áp suất âm", "cơ hoành"])
    saved = app_ctx.mindmap_service.save_mindmap_explanation(
        mm_id,
        key="deep_mechanism:all",
        mode="deep_mechanism",
        focus_node_id="",
        focus_title="Sinh lý hô hấp",
        content_md="## Cơ chế\nKhông khí đi từ nơi áp suất cao đến thấp.",
        source="pasted",
    )
    assert "deep_mechanism:all" in saved

    reloaded = app_ctx.mindmap_service.load_mindmap(mm_id)
    assert reloaded.word_bank == ["áp suất âm", "cơ hoành"]
    assert "deep_mechanism:all" in reloaded.ai_explanations
    assert "áp suất cao đến thấp" in reloaded.ai_explanations["deep_mechanism:all"]["content_md"]

    after_del = app_ctx.mindmap_service.delete_mindmap_explanation(mm_id, "deep_mechanism:all")
    assert "deep_mechanism:all" not in after_del
    reloaded2 = app_ctx.mindmap_service.load_mindmap(mm_id)
    assert reloaded2.word_bank == ["áp suất âm", "cơ hoành"]
    assert reloaded2.ai_explanations == {}
