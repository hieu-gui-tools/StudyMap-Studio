"""Unit & integration tests for Phase 4 Learning Center & Phase 5 Multi-Workspace/Templates/Compare."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from pathlib import Path

from study_map_studio.learning.spaced_repetition import FSRSScheduler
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
