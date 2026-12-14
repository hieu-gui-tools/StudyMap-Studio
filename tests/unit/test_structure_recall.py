"""Unit tests for 2-stage Mindmap Structure Recall, Cloze Fill, Offline & AI Review engine."""

from __future__ import annotations

import httpx

from study_map_studio.ai_prompt.providers import AIProviderConfig, invoke_ai_provider
from study_map_studio.learning.structure_recall import (
    build_ai_review_prompt,
    build_fill_slots,
    build_sentence_template,
    evaluate_fill_answers,
    evaluate_structure,
    extract_target_subtree,
    format_offline_report_markdown,
    render_feedback_html,
)
from study_map_studio.mindmap.models import NodeData


def _build_sample_mindmap() -> tuple[dict[str, NodeData], str]:
    nodes = {
        "root": NodeData(
            id="root",
            parent_id=None,
            title="Sinh lý hô hấp",
            summary="Các quá trình hô hấp ở người",
            sort_order=0,
            depth=0,
            node_type="root",
        ),
        "b1": NodeData(
            id="b1",
            parent_id="root",
            title="1. Thông khí phổi",
            summary="Đưa khí vào và ra phổi nhờ chênh lệch áp suất",
            detail="Tuân theo định luật Boyle P1.V1 = P2.V2",
            keywords=["thông khí", "áp suất"],
            sort_order=0,
            depth=1,
            node_type="branch",
        ),
        "b1_1": NodeData(
            id="b1_1",
            parent_id="b1",
            title="Cơ chế hít vào",
            summary="Chủ động do co cơ hoành và cơ liên sườn ngoài",
            detail="Cơ hoành hạ 1.5 cm chiếm 70% thể tích khí lưu thông",
            keywords=["cơ hoành", "chủ động"],
            sort_order=0,
            depth=2,
            node_type="branch",
        ),
        "b1_1_1": NodeData(
            id="b1_1_1",
            parent_id="b1_1",
            title="Cơ hoành",
            summary="Chi phối bởi dây thần kinh hoành C3-C5",
            keywords=["C3-C5"],
            sort_order=0,
            depth=3,
            node_type="leaf",
        ),
        "b1_2": NodeData(
            id="b1_2",
            parent_id="b1",
            title="Cơ chế thở ra",
            summary="Bình thường là thụ động",
            keywords=["thụ động"],
            sort_order=1,
            depth=2,
            node_type="leaf",
        ),
        "b2": NodeData(
            id="b2",
            parent_id="root",
            title="2. Trao đổi khí",
            summary="Khuếch tán thụ động O2 và CO2 qua màng phế nang mao mạch",
            detail="Định luật Fick",
            keywords=["khuếch tán", "Fick"],
            sort_order=1,
            depth=1,
            node_type="branch",
        ),
        "b2_1": NodeData(
            id="b2_1",
            parent_id="b2",
            title="Màng phế nang mao mạch",
            summary="Gồm 6 lớp mỏng khoảng 0.5 micromet",
            keywords=["6 lớp"],
            sort_order=0,
            depth=2,
            node_type="leaf",
        ),
    }
    return nodes, "root"


def test_extract_target_subtree_respects_depths_1_2_3_and_all() -> None:
    nodes, root_id = _build_sample_mindmap()

    sub1, ch1 = extract_target_subtree(nodes, root_id, max_depth=1)
    assert set(sub1.keys()) == {"root", "b1", "b2"}
    assert ch1["b1"] == []

    sub2, ch2 = extract_target_subtree(nodes, root_id, max_depth=2)
    assert set(sub2.keys()) == {"root", "b1", "b1_1", "b1_2", "b2", "b2_1"}
    assert ch2["b1_1"] == []

    sub3, _ = extract_target_subtree(nodes, root_id, max_depth=3)
    sub_all, _ = extract_target_subtree(nodes, root_id, max_depth=0)
    assert set(sub3.keys()) == set(nodes.keys())
    assert set(sub_all.keys()) == set(nodes.keys())


def test_evaluate_structure_exact_reordered_missing_and_extra() -> None:
    target, t_root = _build_sample_mindmap()

    # Exact Level 2 match even when user swaps branch order (2-child branch vs 1-child branch)
    user_exact_reordered = {
        "ur": NodeData(id="ur", parent_id=None, title="Sinh lý hô hấp", depth=0, sort_order=0),
        "ua": NodeData(id="ua", parent_id="ur", title="Nhánh 1", depth=1, sort_order=0),
        "ua1": NodeData(id="ua1", parent_id="ua", title="Nhánh 1.1", depth=2, sort_order=0),
        "ub": NodeData(id="ub", parent_id="ur", title="Nhánh 2", depth=1, sort_order=1),
        "ub1": NodeData(id="ub1", parent_id="ub", title="Nhánh 2.1", depth=2, sort_order=0),
        "ub2": NodeData(id="ub2", parent_id="ub", title="Nhánh 2.2", depth=2, sort_order=1),
    }
    res_ok = evaluate_structure(target, t_root, user_exact_reordered, "ur", max_depth=2)
    assert res_ok.is_exact_match is True
    assert res_ok.accuracy_percent == 100.0
    assert res_ok.issues == []

    # Missing 1 sub-branch at Level 2
    user_missing = dict(user_exact_reordered)
    user_missing.pop("ub2")
    res_miss = evaluate_structure(target, t_root, user_missing, "ur", max_depth=2)
    assert res_miss.is_exact_match is False
    assert res_miss.accuracy_percent < 100.0
    assert any("thiếu" in iss.lower() for iss in res_miss.issues)

    # Extra branch at Level 1
    user_extra = dict(user_exact_reordered)
    user_extra["uc"] = NodeData(id="uc", parent_id="ur", title="Nhánh 3 dư", depth=1, sort_order=2)
    res_ext = evaluate_structure(target, t_root, user_extra, "ur", max_depth=2)
    assert res_ext.is_exact_match is False
    assert res_ext.node_statuses["uc"] == "extra"
    assert any("dư" in iss.lower() for iss in res_ext.issues)


def test_sentence_template_cloze_offline_grading_and_ai_review() -> None:
    target, t_root = _build_sample_mindmap()

    tpl, blanks = build_sentence_template(
        "1. Thông khí phổi",
        "Đưa khí vào và ra phổi nhờ chênh lệch áp suất",
        ["thông khí", "áp suất"],
        blank_mode="cloze",
    )
    assert "______" in tpl
    assert tpl.startswith("1. ")
    assert len(blanks) >= 2

    tpl_blank, _ = build_sentence_template("1. Thông khí phổi", "", [], blank_mode="blank")
    assert "Tự nhớ" in tpl_blank

    slots = build_fill_slots(target, t_root, max_depth=2, blank_mode="cloze")
    assert len(slots) == 5  # b1, b1_1, b1_2, b2, b2_1

    answers = {
        "b1": "Thong khi phoi nho chenh lech ap suat",  # accent-insensitive exact meaning
        "b1_1": "co che hit vao",  # partial (missing co hoanh, chu dong)
        "b1_2": "",  # blank -> wrong
        "b2": "Trao doi khi khuech tan theo dinh luat Fick",
        "b2_1": "Mang phe nang mao mach gom 6 lop",
    }
    grade = evaluate_fill_answers(slots, answers)
    assert grade.total_slots == 5
    assert grade.correct_count >= 3
    assert grade.wrong_count == 1
    ev_by_id = {e.node_id: e for e in grade.evaluations}
    assert ev_by_id["b1"].status == "correct"
    assert ev_by_id["b1_2"].status == "wrong"
    assert ev_by_id["b1_2"].missing_keywords

    md_report = format_offline_report_markdown("Sinh lý hô hấp", 2, grade)
    assert "Kết quả chấm bài Offline" in md_report
    html_dark = render_feedback_html(md_report, is_dark=True)
    html_light = render_feedback_html(md_report, is_dark=False)
    assert "#14181F" in html_dark
    assert "#FFFFFF" in html_light

    prompt = build_ai_review_prompt("Sinh lý hô hấp", 2, slots, answers, offline_result=grade)
    assert "Sinh lý hô hấp" in prompt
    assert "Cấp 2" in prompt
    assert "Đáp án chuẩn" in prompt
    assert "Cơ chế thở ra" in prompt

    # End-to-end mocked AI API invocation for review
    def _mock_handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={
                "choices": [
                    {
                        "message": {
                            "content": "## Nhận xét AI\n- Điểm: **8.5/10**\n- Lưu ý bổ sung cơ chế thở ra thụ động."
                        }
                    }
                ]
            },
        )

    cfg = AIProviderConfig(provider="openai", api_key="test-key", model="gpt-4o-mini")
    with httpx.Client(transport=httpx.MockTransport(_mock_handler)) as cli:
        ai_text = invoke_ai_provider(cfg, prompt, client=cli)
    assert "8.5/10" in ai_text
