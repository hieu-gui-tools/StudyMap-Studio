"""Unit tests for 2-stage Mindmap Structure Recall, Cloze Fill, Offline & AI Review engine."""

from __future__ import annotations

import httpx

from study_map_studio.ai_prompt.providers import AIProviderConfig, invoke_ai_provider
from study_map_studio.learning.structure_recall import (
    build_ai_review_prompt,
    build_ai_wordbank_prompt,
    build_fill_slots,
    build_sentence_template,
    build_smart_cloze,
    evaluate_fill_answers,
    evaluate_structure,
    extract_target_subtree,
    format_offline_report_markdown,
    make_first_letter_hint,
    make_medium_hint,
    parse_ai_wordbank_response,
    render_feedback_html,
    render_filled_sentence,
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


def test_smart_cloze_extracts_intact_numbers_formulas_phrases_and_modes() -> None:
    # Smart mode preserves units, ranges, formulas, and chemical symbols intact
    tpl_s, segs_s, blanks_s = build_smart_cloze(
        "Áp suất âm khoang màng phổi",
        "Khoảng -4 đến -7 mmHg và chiếm 70% công hô hấp, tuân theo P1.V1 = P2.V2",
        [],
        blank_mode="cloze_smart",
    )
    answers_s = [b.answer for b in blanks_s]
    assert any("P1.V1 = P2.V2" in a for a in answers_s)
    assert any("mmHg" in a for a in answers_s)
    assert any("70%" in a for a in answers_s)
    assert sum(1 for sg in segs_s if sg.is_blank) == len(blanks_s)
    assert "[1]" in tpl_s

    # Level 1 hint never leaks digits of numbers like "70%" or "-4 đến -7 mmHg"
    h1_num = make_first_letter_hint("70%")
    assert "7" not in h1_num
    h2_num = make_medium_hint("70%")
    assert "%" in h2_num

    # Easy mode puts level-1 hint directly into placeholder
    _tpl_e, _segs_e, blanks_e = build_smart_cloze(
        "Cơ chế vận chuyển O2",
        "Chủ yếu gắn với HbO2 trong hồng cầu",
        ["HbO2"],
        blank_mode="cloze_easy",
    )
    assert len(blanks_e) <= 2
    assert "[" in blanks_e[0].placeholder

    # Hard mode masks entire title body (keeping leading number) + summary blanks
    tpl_h, _segs_h, blanks_h = build_smart_cloze(
        "1. Thông khí phổi",
        "Đưa khí qua màng dày 0.5 µm",
        [],
        blank_mode="cloze_hard",
    )
    assert tpl_h.startswith("1. ")
    assert blanks_h[0].answer == "Thông khí phổi"
    assert any("0.5" in b.answer for b in blanks_h[1:])


def test_per_blank_cloze_grading_strict_numbers_and_render_filled() -> None:
    nodes = {
        "r": NodeData(id="r", parent_id=None, title="Hô hấp", depth=0, sort_order=0),
        "n1": NodeData(
            id="n1",
            parent_id="r",
            title="Hít vào bằng cơ hoành",
            summary="Chiếm 70% thông khí lúc nghỉ, thần kinh C3-C5",
            keywords=["cơ hoành"],
            depth=1,
            sort_order=0,
        ),
    }
    slots = build_fill_slots(nodes, "r", max_depth=1, blank_mode="cloze_smart")
    assert len(slots) == 1
    slot = slots[0]
    assert len(slot.cloze_blanks) >= 2

    # Build exact answers for all blanks except replace percentage '70%' with wrong '60%'
    wrong_num_list: list[str] = []
    exact_list: list[str] = []
    for b in slot.cloze_blanks:
        exact_list.append(b.answer)
        if "70" in b.answer:
            wrong_num_list.append("60%")
        else:
            wrong_num_list.append(b.answer)

    rendered = render_filled_sentence(slot, exact_list)
    assert "____" not in rendered
    assert "Hít vào" in rendered

    res_ok = evaluate_fill_answers(slots, {}, blank_answers={slot.node_id: exact_list})
    assert res_ok.evaluations[0].status == "correct"
    assert res_ok.evaluations[0].score_percent >= 95.0

    res_bad_num = evaluate_fill_answers(slots, {}, blank_answers={slot.node_id: wrong_num_list})
    bad_blanks = [br for br in res_bad_num.evaluations[0].blank_results if "70" in br.expected_answer]
    assert bad_blanks
    assert bad_blanks[0].status == "wrong"
    assert "Sai số liệu" in bad_blanks[0].feedback


def test_ai_wordbank_prompt_and_response_parser() -> None:
    nodes, root_id = _build_sample_mindmap()
    slots = build_fill_slots(nodes, root_id, max_depth=1, blank_mode="cloze_smart")
    wb_prompt = build_ai_wordbank_prompt(
        "Sinh lý hô hấp",
        1,
        slots,
        existing_terms=["thông khí phổi"],
    )
    assert "Sinh lý hô hấp" in wb_prompt
    assert "word_bank" in wb_prompt
    assert "distractors" in wb_prompt
    assert "thông khí phổi" in wb_prompt

    fenced_obj = """```json
    {
      "word_bank": ["Thông khí phổi", "Trao đổi khí", "thông khí phổi"],
      "distractors": ["Áp suất dương", "Khuếch tán chủ động"]
    }
    ```"""
    parsed_obj = parse_ai_wordbank_response(fenced_obj)
    assert parsed_obj == ["Thông khí phổi", "Trao đổi khí", "Áp suất dương", "Khuếch tán chủ động"]

    parsed_arr = parse_ai_wordbank_response('["C3-C5", "70%", "60%"]')
    assert parsed_arr == ["C3-C5", "70%", "60%"]

    parsed_lines = parse_ai_wordbank_response("- P1.V1 = P2.V2\n2. HbO2\n• Surfactant")
    assert parsed_lines == ["P1.V1 = P2.V2", "HbO2", "Surfactant"]
