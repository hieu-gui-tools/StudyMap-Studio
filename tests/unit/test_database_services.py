"""Unit tests for SQLite integrity, Subject/Course/Topic, 20-question Outline, Mindmap & Search."""

from __future__ import annotations

from study_map_studio.core.constants import QuestionStatus
from study_map_studio.mindmap.models import NodeData, ViewStateData
from study_map_studio.ui.context import AppContext


def test_subject_course_topic_and_20_questions(app_ctx: AppContext) -> None:
    ok, msg = app_ctx.db.check_integrity()
    assert ok and msg == "ok"

    subj = app_ctx.subject_service.create_subject(
        app_ctx.workspace_id, "Sinh lý học", code="SLH", icon="🫁"
    )
    course = app_ctx.subject_service.create_course(subj.id, "Sinh lý hô hấp")
    # Topic under course AND direct topic under subject
    t_course = app_ctx.subject_service.create_topic(subj.id, "Thông khí phổi", course_id=course.id)
    t_direct = app_ctx.subject_service.create_topic(subj.id, "Tổng quan trực tiếp")
    assert t_course.course_id == course.id
    assert t_direct.course_id is None

    outline = app_ctx.outline_service.create_outline(
        subj.id, "Đề cương ôn tập cuối kỳ", course_id=course.id, topic_id=t_course.id
    )
    bulk_text = "\n".join(f"Câu {i:02d}: Trình bày vấn đề số {i}." for i in range(1, 21))
    created = app_ctx.outline_service.bulk_add_questions(outline.id, bulk_text)
    assert len(created) == 20

    rows, kpi = app_ctx.outline_service.get_outline_questions(outline.id)
    assert kpi.total == 20
    assert kpi.without_mindmap == 20
    assert kpi.with_mindmap == 0

    # Reorder first question to the end
    reordered_ids = [r.id for r in rows[1:]] + [rows[0].id]
    app_ctx.outline_service.reorder_questions(outline.id, reordered_ids)
    rows2, _ = app_ctx.outline_service.get_outline_questions(outline.id)
    assert rows2[-1].id == rows[0].id

    # Create Mindmap for Question -> status transitions to draft & KPI updates
    mm = app_ctx.mindmap_service.create_mindmap(
        app_ctx.workspace_id, "Câu 02 Mindmap", question_id=rows2[0].id
    )
    rows3, kpi3 = app_ctx.outline_service.get_outline_questions(outline.id)
    assert kpi3.with_mindmap == 1
    assert rows3[0].status == QuestionStatus.DRAFT.value
    assert rows3[0].mindmap_id == mm.id


def test_mindmap_save_versions_convert_and_search(app_ctx: AppContext) -> None:
    subj = app_ctx.subject_service.create_subject(app_ctx.workspace_id, "Giải phẫu")
    mm = app_ctx.mindmap_service.create_mindmap(
        app_ctx.workspace_id, "Hệ tuần hoàn", subject_id=subj.id
    )
    agg = app_ctx.mindmap_service.load_mindmap(mm.id)
    root_id = agg.root_node_id

    n1 = NodeData(id="node_a", parent_id=root_id, title="Tim mạch", sort_order=0, depth=1)
    n2 = NodeData(id="node_b", parent_id="node_a", title="Van hai lá", sort_order=0, depth=2)
    nodes = {root_id: agg.nodes[root_id], "node_a": n1, "node_b": n2}
    vs = ViewStateData(expanded_ids={root_id, "node_a"}, selected_node_id="node_b")
    app_ctx.mindmap_service.save_mindmap_state(mm.id, nodes, root_id, vs)

    reloaded = app_ctx.mindmap_service.load_mindmap(mm.id)
    assert reloaded.child_counts[root_id] == 1
    assert reloaded.child_counts["node_a"] == 1
    assert reloaded.view_state.expanded_ids == {root_id, "node_a"}

    # Versioning
    ver = app_ctx.mindmap_service.create_version_snapshot(mm.id, label="Bản ổn định")
    assert ver.node_count == 3

    # Convert node_a subtree to standalone Topic + Mindmap
    new_topic, new_mm = app_ctx.mindmap_service.convert_node_to_topic(mm.id, "node_a")
    assert new_topic.name == "Tim mạch"
    new_agg = app_ctx.mindmap_service.load_mindmap(new_mm.id)
    assert len(new_agg.nodes) == 2

    # Diacritic-insensitive Global Search finds "Van hai lá" via "van hai la"
    hits = app_ctx.search_service.search(app_ctx.workspace_id, "van hai la")
    assert any(h.entity_type == "mindmap_node" and h.title == "Van hai lá" for h in hits)


def test_reorder_renumber_and_sync_mindmap_titles(app_ctx: AppContext) -> None:
    subj = app_ctx.subject_service.create_subject(app_ctx.workspace_id, "Sinh lý học")
    outline = app_ctx.outline_service.create_outline(subj.id, "Đề cương ôn tập")
    qs = app_ctx.outline_service.bulk_add_questions(
        outline.id,
        "Câu 01: Thông khí phổi\nCâu 02: Trao đổi khí\nCâu 03: Điều hòa hô hấp",
    )
    q1, q2, q3 = qs[0], qs[1], qs[2]

    mm1 = app_ctx.mindmap_service.create_mindmap(
        app_ctx.workspace_id, "Câu 01. Thông khí phổi", question_id=q1.id
    )
    # Mindmap on q3 without number prefix should also get synced cleanly
    mm3 = app_ctx.mindmap_service.create_mindmap(
        app_ctx.workspace_id, "Điều hòa hô hấp", question_id=q3.id
    )

    # 1. Move q3 (pos 3) -> pos 1: auto-renumbers Câu 01..03 and syncs Mindmap + Root titles
    app_ctx.outline_service.move_question_to_position(outline.id, q3.id, 1)
    rows, _ = app_ctx.outline_service.get_outline_questions(outline.id)
    assert [r.id for r in rows] == [q3.id, q1.id, q2.id]
    assert [r.question_number for r in rows] == ["Câu 01", "Câu 02", "Câu 03"]

    agg3 = app_ctx.mindmap_service.load_mindmap(mm3.id)
    assert agg3.title == "Câu 01. Điều hòa hô hấp"
    assert agg3.nodes[agg3.root_node_id].title == "Câu 01. Điều hòa hô hấp"

    agg1 = app_ctx.mindmap_service.load_mindmap(mm1.id)
    assert agg1.title == "Câu 02. Thông khí phổi"
    assert agg1.nodes[agg1.root_node_id].title == "Câu 02. Thông khí phổi"

    # 2. Edit q1 title (now Câu 02): Mindmap + Root Node sync to new title with Câu 02 prefix
    app_ctx.outline_service.update_question(q1.id, title="Thông khí phổi chuyên sâu")
    agg1_edited = app_ctx.mindmap_service.load_mindmap(mm1.id)
    assert agg1_edited.title == "Câu 02. Thông khí phổi chuyên sâu"
    assert agg1_edited.nodes[agg1_edited.root_node_id].title == "Câu 02. Thông khí phổi chuyên sâu"

    # 3. Delete q3 (now Câu 01): remaining questions renumber & q1's Mindmap becomes Câu 01
    app_ctx.outline_service.delete_question(q3.id)
    rows_after_del, _ = app_ctx.outline_service.get_outline_questions(outline.id)
    assert [r.id for r in rows_after_del] == [q1.id, q2.id]
    assert [r.question_number for r in rows_after_del] == ["Câu 01", "Câu 02"]

    agg1_after_del = app_ctx.mindmap_service.load_mindmap(mm1.id)
    assert agg1_after_del.title == "Câu 01. Thông khí phổi chuyên sâu"
    assert agg1_after_del.nodes[agg1_after_del.root_node_id].title == "Câu 01. Thông khí phổi chuyên sâu"
