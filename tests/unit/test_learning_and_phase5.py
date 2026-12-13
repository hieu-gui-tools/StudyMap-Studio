"""Unit & integration tests for Phase 4 Learning Center & Phase 5 Multi-Workspace/Templates/Compare."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from pathlib import Path

from study_map_studio.learning.spaced_repetition import FSRSScheduler
from study_map_studio.mindmap.models import NodeData, ViewStateData
from study_map_studio.ui.context import AppContext


def test_fsrs_study_mode_flashcards_quiz_planner_and_analytics(app_ctx: AppContext) -> None:
    outline_id = app_ctx.demo_service.seed_physiology_demo(app_ctx.workspace_id)
    rows, _ = app_ctx.outline_service.get_outline_questions(outline_id)
    mm_id = rows[0].mindmap_id
    assert mm_id is not None

    # 1. FSRS Scheduler
    s_again = FSRSScheduler.schedule(
        rating=1, fsrs_state="new", stability=0.0, difficulty=5.0, reps=0, lapses=0
    )
    assert s_again.lapses == 1
    assert s_again.interval_days < 0.05

    s_good1 = FSRSScheduler.schedule(
        rating=3, fsrs_state="new", stability=0.0, difficulty=5.0, reps=0, lapses=0
    )
    s_good2 = FSRSScheduler.schedule(
        rating=3,
        fsrs_state=s_good1.fsrs_state,
        stability=s_good1.stability,
        difficulty=s_good1.difficulty,
        reps=s_good1.reps,
        lapses=s_good1.lapses,
    )
    assert s_good2.interval_days > s_good1.interval_days

    # 2. StudyModeService session & node rating
    agg = app_ctx.mindmap_service.load_mindmap(mm_id)
    sess_id = app_ctx.study_mode_service.start_session(app_ctx.workspace_id, mm_id, mode="hide_reveal")
    first_child_id = next(nid for nid in agg.nodes if nid != agg.root_node_id)
    rating_res = app_ctx.study_mode_service.rate_node(mm_id, first_child_id, "remembered")
    assert rating_res.rating == "remembered"
    app_ctx.study_mode_service.end_session(sess_id, duration_seconds=180, nodes_reviewed=4)

    # 3. FlashcardService auto-generation & FSRS review
    created_cards = app_ctx.flashcard_service.generate_from_mindmap(app_ctx.workspace_id, mm_id)
    assert created_cards >= 5
    cards = app_ctx.flashcard_service.list_flashcards(app_ctx.workspace_id, mindmap_id=mm_id)
    reviewed = app_ctx.flashcard_service.review_flashcard(cards[0].id, 3)
    assert reviewed.reps == 1
    assert app_ctx.flashcard_service.toggle_hard(cards[0].id) is True

    # 4. QuizService generation across all 6 question types & grading
    quiz = app_ctx.quiz_service.generate_from_mindmaps(
        app_ctx.workspace_id,
        [mm_id],
        title="Đề test tổng hợp",
        question_types=["mcq", "true_false", "fill_blank", "short_answer", "matching", "essay"],
        max_questions=6,
    )
    assert len(quiz.questions) == 6
    perfect_answers = {qq.id: qq.correct_answer for qq in quiz.questions}
    grade = app_ctx.quiz_service.submit_attempt(quiz.id, perfect_answers)
    assert grade.score == 100.0

    # 5. Analytics & Study Planner
    ov = app_ctx.analytics_service.get_overview(app_ctx.workspace_id)
    assert ov.study_hours >= 0.05
    series_day = app_ctx.analytics_service.get_study_series(app_ctx.workspace_id, "day")
    assert len(series_day) == 7
    assert len(app_ctx.analytics_service.get_study_series(app_ctx.workspace_id, "week")) == 4
    assert len(app_ctx.analytics_service.get_study_series(app_ctx.workspace_id, "month")) == 6

    plan = app_ctx.planner_service.create_plan(
        app_ctx.workspace_id, "Kế hoạch tuần 1", target_date="2026-12-20", daily_goal=5
    )
    app_ctx.planner_service.increment_plan_progress(plan.id, 2)
    assert app_ctx.planner_service.list_plans(app_ctx.workspace_id)[0].completed_questions == 2

    sched = app_ctx.planner_service.add_schedule(
        app_ctx.workspace_id, "Ôn lại Câu 01", datetime.now(UTC) + timedelta(days=1)
    )
    app_ctx.planner_service.toggle_schedule_done(sched.id)
    assert app_ctx.planner_service.list_schedules(app_ctx.workspace_id)[0].is_completed is True


def test_phase5_multi_workspace_templates_and_compare(app_ctx: AppContext, tmp_path: Path) -> None:
    app_ctx.demo_service.seed_physiology_demo(app_ctx.workspace_id)

    # 1. Templates (6 built-in + custom save + create from template)
    tpls = app_ctx.template_service.list_templates()
    assert len(tpls) >= 6
    mm_from_tpl = app_ctx.template_service.create_mindmap_from_template(
        app_ctx.workspace_id, tpls[0].id, custom_title="Viêm phổi cộng đồng"
    )
    agg_tpl = app_ctx.mindmap_service.load_mindmap(mm_from_tpl)
    assert agg_tpl.title == "Viêm phổi cộng đồng"
    assert len(agg_tpl.nodes) >= 5

    custom_tpl = app_ctx.template_service.save_mindmap_as_template(mm_from_tpl, "Mẫu Viêm Phổi")
    assert custom_tpl.is_builtin is False

    # 2. Knowledge Comparison
    mms = app_ctx.mindmap_service.list_mindmaps(app_ctx.workspace_id)
    assert len(mms) >= 2
    rep_same = app_ctx.compare_service.compare_mindmaps(mms[0].id, mms[0].id)
    assert rep_same.similarity_percent == 100.0
    rep_diff = app_ctx.compare_service.compare_mindmaps(mms[0].id, mms[1].id)
    assert rep_diff.count_a > 0 and rep_diff.count_b > 0

    # 3. Multi-Workspace + Export/Import .zip package
    ws2 = app_ctx.workspace_service.create_workspace("Học kỳ 2")
    app_ctx.workspace_service.rename_workspace(ws2.id, "Học kỳ 2 - Đã đổi tên")
    pkg_zip = tmp_path / "exports" / "ws_export.zip"
    app_ctx.workspace_service.export_workspace_package(app_ctx.workspace_id, pkg_zip)
    assert pkg_zip.is_file()

    ws_imported = app_ctx.workspace_service.import_workspace_package(pkg_zip)
    imported_summary = app_ctx.workspace_service.get_dashboard_summary(ws_imported.id)
    assert imported_summary.total_questions == 20
    assert imported_summary.total_mindmaps >= 2

    app_ctx.workspace_service.delete_workspace(ws2.id)


def test_study_center_and_quiz_filtering_by_subject_topic_outline(app_ctx: AppContext) -> None:
    ws = app_ctx.workspace_id
    s1 = app_ctx.subject_service.create_subject(ws, "Giải phẫu học", code="GP", icon="🦴")
    s2 = app_ctx.subject_service.create_subject(ws, "Hóa sinh", code="HS", icon="🧪")

    t1 = app_ctx.subject_service.create_topic(s1.id, "Hệ tuần hoàn")
    t2 = app_ctx.subject_service.create_topic(s2.id, "Chuyển hóa Lipid")

    o1 = app_ctx.outline_service.create_outline(s1.id, "Đề cương Tim mạch", topic_id=t1.id)
    o2 = app_ctx.outline_service.create_outline(s2.id, "Đề cương Chuyển hóa", topic_id=t2.id)

    qs1 = app_ctx.outline_service.bulk_add_questions(o1.id, "Câu 01: Cấu tạo tim")
    qs2 = app_ctx.outline_service.bulk_add_questions(o2.id, "Câu 01: Chu trình Krebs")
    app_ctx.outline_service.update_question(qs1[0].id, notes="Ghi chú tim mạch", is_favorite=True)
    app_ctx.outline_service.update_question(qs2[0].id, notes="Ghi chú chuyển hóa", is_favorite=True)

    mm_o1 = app_ctx.mindmap_service.create_mindmap(ws, "MM Đề cương Tim", question_id=qs1[0].id)
    mm_t1 = app_ctx.mindmap_service.create_mindmap(
        ws, "MM Chủ đề Tuần hoàn", subject_id=s1.id, topic_id=t1.id
    )
    mm_o2 = app_ctx.mindmap_service.create_mindmap(ws, "MM Đề cương Hóa sinh", question_id=qs2[0].id)

    for mid, child_title in (
        (mm_o1.id, "Tâm nhĩ phải"),
        (mm_t1.id, "Động mạch chủ"),
        (mm_o2.id, "Acetyl-CoA"),
    ):
        agg = app_ctx.mindmap_service.load_mindmap(mid)
        rid = agg.root_node_id
        nodes = dict(agg.nodes)
        nodes[f"c_{mid}"] = NodeData(
            id=f"c_{mid}",
            parent_id=rid,
            title=child_title,
            summary=f"Tóm tắt {child_title}",
            notes=f"Note {child_title}",
            is_bookmarked=True,
            sort_order=0,
            depth=1,
        )
        app_ctx.mindmap_service.save_mindmap_state(
            mid, nodes, rid, ViewStateData(expanded_ids={rid}, selected_node_id=rid)
        )

    # Topic listing by workspace & subject
    assert len(app_ctx.subject_service.list_workspace_topics(ws)) == 2
    s1_topics = app_ctx.subject_service.list_workspace_topics(ws, subject_id=s1.id)
    assert [t.id for t in s1_topics] == [t1.id]

    # Mindmap filtering: Subject / Topic / Outline Set
    assert {m.id for m in app_ctx.mindmap_service.list_mindmaps(ws, subject_id=s1.id)} == {
        mm_o1.id,
        mm_t1.id,
    }
    assert {m.id for m in app_ctx.mindmap_service.list_mindmaps(ws, topic_id=t1.id)} == {
        mm_o1.id,
        mm_t1.id,
    }
    assert [m.id for m in app_ctx.mindmap_service.list_mindmaps(ws, outline_set_id=o1.id)] == [
        mm_o1.id
    ]
    assert [m.id for m in app_ctx.mindmap_service.list_mindmaps(ws, outline_set_id=o2.id)] == [
        mm_o2.id
    ]

    # Notes & bookmarks filtering
    nb_o1 = app_ctx.analytics_service.list_notes_and_bookmarks(ws, outline_set_id=o1.id)
    assert any("Cấu tạo tim" in x.title for x in nb_o1)
    assert any(x.title == "Tâm nhĩ phải" for x in nb_o1)
    assert not any("Krebs" in x.title or x.title == "Acetyl-CoA" for x in nb_o1)

    nb_t1 = app_ctx.analytics_service.list_notes_and_bookmarks(ws, topic_id=t1.id)
    assert any(x.title == "Động mạch chủ" for x in nb_t1)
    assert not any(x.title == "Acetyl-CoA" for x in nb_t1)

    # Quiz generation stores scope & list_quiz_sets filters accurately
    q_o1 = app_ctx.quiz_service.generate_from_mindmaps(ws, [mm_o1.id], title="Đề Tim")
    q_t1 = app_ctx.quiz_service.generate_from_mindmaps(ws, [mm_t1.id], title="Đề Chủ đề Tuần hoàn")
    q_o2 = app_ctx.quiz_service.generate_from_mindmaps(ws, [mm_o2.id], title="Đề Hóa sinh")

    assert q_o1.subject_id == s1.id
    assert q_o1.topic_id == t1.id
    assert q_o1.outline_set_id == o1.id
    assert q_t1.outline_set_id is None
    assert q_t1.topic_id == t1.id

    assert {x.id for x in app_ctx.quiz_service.list_quiz_sets(ws, subject_id=s1.id)} == {
        q_o1.id,
        q_t1.id,
    }
    assert {x.id for x in app_ctx.quiz_service.list_quiz_sets(ws, topic_id=t1.id)} == {
        q_o1.id,
        q_t1.id,
    }
    assert [x.id for x in app_ctx.quiz_service.list_quiz_sets(ws, outline_set_id=o1.id)] == [
        q_o1.id
    ]
    assert [x.id for x in app_ctx.quiz_service.list_quiz_sets(ws, outline_set_id=o2.id)] == [
        q_o2.id
    ]

    # Starred filtering, toggle_mindmap_favorite, favorite_only outline filter & global theme
    app_ctx.outline_service.update_question(qs2[0].id, is_favorite=False)
    starred_mms = app_ctx.mindmap_service.list_mindmaps(ws, starred_only=True)
    assert mm_o1.id in {m.id for m in starred_mms}
    assert mm_o2.id not in {m.id for m in starred_mms}

    new_fav_state = app_ctx.mindmap_service.toggle_mindmap_favorite(mm_o2.id)
    assert new_fav_state is True
    assert mm_o2.id in {m.id for m in app_ctx.mindmap_service.list_mindmaps(ws, starred_only=True)}

    fav_rows, _ = app_ctx.outline_service.get_outline_questions(o1.id, favorite_only=True)
    assert [r.id for r in fav_rows] == [qs1[0].id]

    updated_count = app_ctx.mindmap_service.apply_theme_to_all(ws, "dark_graphite")
    assert updated_count == 3
    for mm_item in app_ctx.mindmap_service.list_mindmaps(ws):
        assert mm_item.theme_id == "dark_graphite"
        assert app_ctx.mindmap_service.load_mindmap(mm_item.id).view_state.theme_id == "dark_graphite"
