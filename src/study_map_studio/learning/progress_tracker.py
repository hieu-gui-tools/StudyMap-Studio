"""LearningAnalyticsService & StudyPlannerService + Notes/Bookmarks search."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta

from sqlalchemy import func, or_, select

from study_map_studio.core.constants import QuestionStatus
from study_map_studio.core.exceptions import ValidationError
from study_map_studio.database.base import utc_now
from study_map_studio.database.database import DatabaseManager
from study_map_studio.models.mindmap import Mindmap
from study_map_studio.models.mindmap_node import MindmapNode
from study_map_studio.models.outline import OutlineSet
from study_map_studio.models.question import Question
from study_map_studio.models.study import Flashcard, ReviewSchedule, StudyPlan, StudySession
from study_map_studio.models.subject import Subject
from study_map_studio.utils.text import normalize_vi_search


@dataclass(slots=True)
class AnalyticsOverview:
    total_subjects: int
    total_outlines: int
    total_questions: int
    total_mindmaps: int
    completed_mindmaps: int
    studied_questions: int
    mastered_questions: int
    study_hours: float
    due_flashcards: int


@dataclass(slots=True)
class TimeSeriesPoint:
    label: str
    minutes: int
    sessions: int


@dataclass(slots=True)
class StudyPlanItem:
    id: str
    title: str
    target_date: str
    daily_goal_questions: int
    completed_questions: int
    notes: str
    is_active: bool


@dataclass(slots=True)
class ReviewScheduleItem:
    id: str
    title: str
    due_date_text: str
    is_completed: bool
    reminder_note: str
    question_id: str | None
    mindmap_id: str | None


@dataclass(slots=True)
class NoteBookmarkItem:
    source_type: str  # "question" | "mindmap_node"
    entity_id: str
    parent_id: str
    title: str
    note_text: str
    is_bookmarked: bool


class LearningAnalyticsService:
    def __init__(self, db: DatabaseManager) -> None:
        self._db = db

    def get_overview(self, workspace_id: str) -> AnalyticsOverview:
        now = utc_now()
        with self._db.session_scope() as session:
            subj_ids = list(
                session.scalars(
                    select(Subject.id).where(
                        Subject.workspace_id == workspace_id,
                        Subject.is_archived.is_(False),
                    )
                )
            )
            outline_ids = (
                list(
                    session.scalars(
                        select(OutlineSet.id).where(OutlineSet.subject_id.in_(subj_ids))
                    )
                )
                if subj_ids
                else []
            )
            if outline_ids:
                questions = list(
                    session.scalars(
                        select(Question).where(Question.outline_set_id.in_(outline_ids))
                    )
                )
            else:
                questions = []

            studied = sum(
                1
                for q in questions
                if q.status
                in (
                    QuestionStatus.STUDYING.value,
                    QuestionStatus.REVIEWED.value,
                    QuestionStatus.MASTERED.value,
                )
            )
            mastered = sum(1 for q in questions if q.status == QuestionStatus.MASTERED.value)

            mindmaps = list(
                session.scalars(select(Mindmap).where(Mindmap.workspace_id == workspace_id))
            )
            completed_mm = sum(
                1 for m in mindmaps if m.status in ("reviewed", "mastered", "ready")
            )

            total_secs = (
                session.scalar(
                    select(func.sum(StudySession.duration_seconds)).where(
                        StudySession.workspace_id == workspace_id
                    )
                )
                or 0
            )
            due_cards = (
                session.scalar(
                    select(func.count(Flashcard.id)).where(
                        Flashcard.workspace_id == workspace_id,
                        Flashcard.next_due_at <= now,
                    )
                )
                or 0
            )
            return AnalyticsOverview(
                total_subjects=len(subj_ids),
                total_outlines=len(outline_ids),
                total_questions=len(questions),
                total_mindmaps=len(mindmaps),
                completed_mindmaps=completed_mm,
                studied_questions=studied,
                mastered_questions=mastered,
                study_hours=round(float(total_secs) / 3600.0, 2),
                due_flashcards=int(due_cards),
            )

    def get_study_series(self, workspace_id: str, period: str = "day") -> list[TimeSeriesPoint]:
        """Return progress series grouped by 'day' (7 days), 'week' (4 weeks), or 'month' (6 months)."""
        now = datetime.now().astimezone()
        with self._db.session_scope() as session:
            sessions = list(
                session.scalars(
                    select(StudySession).where(StudySession.workspace_id == workspace_id)
                )
            )

        buckets: list[tuple[str, callable]] = []
        if period == "week":
            for w in range(3, -1, -1):
                start = (now - timedelta(days=now.weekday() + 7 * w)).date()
                end = start + timedelta(days=6)
                lbl = f"T{start.strftime('%d/%m')}"
                buckets.append((lbl, lambda dt, s=start, e=end: s <= dt.date() <= e))
        elif period == "month":
            cur_y, cur_m = now.year, now.month
            ym_list = []
            for _ in range(6):
                ym_list.append((cur_y, cur_m))
                cur_m -= 1
                if cur_m == 0:
                    cur_m = 12
                    cur_y -= 1
            for y, m in reversed(ym_list):
                buckets.append((f"{m:02d}/{str(y)[2:]}", lambda dt, yy=y, mm=m: dt.year == yy and dt.month == mm))
        else:
            for d in range(6, -1, -1):
                day = (now - timedelta(days=d)).date()
                buckets.append((day.strftime("%d/%m"), lambda dt, target=day: dt.date() == target))

        points: list[TimeSeriesPoint] = []
        for lbl, matcher in buckets:
            mins = 0
            cnt = 0
            for ss in sessions:
                dt = ss.started_at.astimezone() if ss.started_at else now
                if matcher(dt):
                    mins += max(1, ss.duration_seconds // 60) if ss.duration_seconds else 1
                    cnt += 1
            points.append(TimeSeriesPoint(label=lbl, minutes=mins, sessions=cnt))
        return points

    def list_review_today_questions(self, workspace_id: str, limit: int = 12) -> list[tuple[str, str, str, str]]:
        """Return [(question_id, outline_set_id, label, status_vi)] needing review."""
        with self._db.session_scope() as session:
            subj_ids = list(
                session.scalars(select(Subject.id).where(Subject.workspace_id == workspace_id))
            )
            if not subj_ids:
                return []
            out_ids = list(
                session.scalars(select(OutlineSet.id).where(OutlineSet.subject_id.in_(subj_ids)))
            )
            if not out_ids:
                return []
            qs = list(
                session.scalars(
                    select(Question)
                    .where(
                        Question.outline_set_id.in_(out_ids),
                        Question.status.in_(
                            [
                                QuestionStatus.REVIEWED.value,
                                QuestionStatus.STUDYING.value,
                                QuestionStatus.READY.value,
                            ]
                        ),
                    )
                    .order_by(Question.updated_at.desc())
                    .limit(limit)
                )
            )
            return [
                (
                    q.id,
                    q.outline_set_id,
                    f"{q.question_number}: {q.title}",
                    QuestionStatus(q.status).label_vi,
                )
                for q in qs
            ]

    def list_notes_and_bookmarks(
        self,
        workspace_id: str,
        *,
        query: str = "",
        bookmarked_only: bool = False,
        subject_id: str | None = None,
        topic_id: str | None = None,
        outline_set_id: str | None = None,
    ) -> list[NoteBookmarkItem]:
        norm_q = normalize_vi_search(query)
        results: list[NoteBookmarkItem] = []
        with self._db.session_scope() as session:
            # Question notes & favorites
            subj_stmt = select(Subject.id).where(Subject.workspace_id == workspace_id)
            if subject_id:
                subj_stmt = subj_stmt.where(Subject.id == subject_id)
            subj_ids = list(session.scalars(subj_stmt))
            if subj_ids:
                out_stmt = select(OutlineSet.id).where(OutlineSet.subject_id.in_(subj_ids))
                if topic_id:
                    out_stmt = out_stmt.where(OutlineSet.topic_id == topic_id)
                if outline_set_id:
                    out_stmt = out_stmt.where(OutlineSet.id == outline_set_id)
                out_ids = list(session.scalars(out_stmt))
                if out_ids:
                    for q in session.scalars(select(Question).where(Question.outline_set_id.in_(out_ids))):
                        if bookmarked_only and not q.is_favorite:
                            continue
                        if not q.is_favorite and not q.notes.strip():
                            continue
                        if norm_q and norm_q not in normalize_vi_search(f"{q.title} {q.notes}"):
                            continue
                        results.append(
                            NoteBookmarkItem(
                                source_type="question",
                                entity_id=q.id,
                                parent_id=q.outline_set_id,
                                title=f"{q.question_number}: {q.title}",
                                note_text=q.notes,
                                is_bookmarked=q.is_favorite,
                            )
                        )

            # Mindmap node notes & bookmarks
            mm_stmt = select(Mindmap.id).where(Mindmap.workspace_id == workspace_id)
            if subject_id:
                mm_stmt = mm_stmt.where(Mindmap.subject_id == subject_id)
            if topic_id:
                outline_q_ids = (
                    select(Question.id)
                    .join(OutlineSet, Question.outline_set_id == OutlineSet.id)
                    .where(OutlineSet.topic_id == topic_id)
                )
                mm_stmt = mm_stmt.where(
                    or_(Mindmap.topic_id == topic_id, Mindmap.question_id.in_(outline_q_ids))
                )
            if outline_set_id:
                q_ids_in_outline = select(Question.id).where(
                    Question.outline_set_id == outline_set_id
                )
                mm_stmt = mm_stmt.where(Mindmap.question_id.in_(q_ids_in_outline))
            mm_ids = list(session.scalars(mm_stmt))
            if mm_ids:
                for nd in session.scalars(
                    select(MindmapNode).where(MindmapNode.mindmap_id.in_(mm_ids))
                ):
                    if bookmarked_only and not nd.is_bookmarked:
                        continue
                    if not nd.is_bookmarked and not nd.notes.strip():
                        continue
                    if norm_q and norm_q not in normalize_vi_search(
                        f"{nd.title} {nd.notes} {nd.summary}"
                    ):
                        continue
                    results.append(
                        NoteBookmarkItem(
                            source_type="mindmap_node",
                            entity_id=nd.id,
                            parent_id=nd.mindmap_id,
                            title=nd.title,
                            note_text=nd.notes or nd.summary,
                            is_bookmarked=nd.is_bookmarked,
                        )
                    )
        return results


class StudyPlannerService:
    def __init__(self, db: DatabaseManager) -> None:
        self._db = db

    def list_plans(self, workspace_id: str) -> list[StudyPlanItem]:
        with self._db.session_scope() as session:
            plans = list(
                session.scalars(
                    select(StudyPlan)
                    .where(StudyPlan.workspace_id == workspace_id)
                    .order_by(StudyPlan.target_date, StudyPlan.created_at.desc())
                )
            )
            return [
                StudyPlanItem(
                    id=p.id,
                    title=p.title,
                    target_date=p.target_date,
                    daily_goal_questions=p.daily_goal_questions,
                    completed_questions=p.completed_questions,
                    notes=p.notes,
                    is_active=p.is_active,
                )
                for p in plans
            ]

    def create_plan(
        self,
        workspace_id: str,
        title: str,
        *,
        target_date: str,
        daily_goal: int = 5,
        notes: str = "",
    ) -> StudyPlanItem:
        if not title.strip():
            raise ValidationError("Tên kế hoạch học tập không được để trống.")
        with self._db.session_scope() as session:
            p = StudyPlan(
                workspace_id=workspace_id,
                title=title.strip(),
                target_date=target_date,
                daily_goal_questions=max(1, int(daily_goal)),
                notes=notes.strip(),
            )
            session.add(p)
            session.flush()
            return StudyPlanItem(
                id=p.id,
                title=p.title,
                target_date=p.target_date,
                daily_goal_questions=p.daily_goal_questions,
                completed_questions=p.completed_questions,
                notes=p.notes,
                is_active=p.is_active,
            )

    def increment_plan_progress(self, plan_id: str, delta: int = 1) -> None:
        with self._db.session_scope() as session:
            p = session.get(StudyPlan, plan_id)
            if p is not None:
                p.completed_questions = max(0, p.completed_questions + delta)
                session.flush()

    def delete_plan(self, plan_id: str) -> None:
        with self._db.session_scope() as session:
            p = session.get(StudyPlan, plan_id)
            if p is not None:
                session.delete(p)

    def list_schedules(self, workspace_id: str) -> list[ReviewScheduleItem]:
        with self._db.session_scope() as session:
            rows = list(
                session.scalars(
                    select(ReviewSchedule)
                    .where(ReviewSchedule.workspace_id == workspace_id)
                    .order_by(ReviewSchedule.is_completed, ReviewSchedule.due_date)
                )
            )
            return [
                ReviewScheduleItem(
                    id=r.id,
                    title=r.title,
                    due_date_text=r.due_date.astimezone().strftime("%d/%m/%Y"),
                    is_completed=r.is_completed,
                    reminder_note=r.reminder_note,
                    question_id=r.question_id,
                    mindmap_id=r.mindmap_id,
                )
                for r in rows
            ]

    def add_schedule(
        self,
        workspace_id: str,
        title: str,
        due_date: datetime,
        *,
        reminder_note: str = "",
        question_id: str | None = None,
        mindmap_id: str | None = None,
    ) -> ReviewScheduleItem:
        if not title.strip():
            raise ValidationError("Nội dung lịch ôn tập không được để trống.")
        with self._db.session_scope() as session:
            r = ReviewSchedule(
                workspace_id=workspace_id,
                question_id=question_id,
                mindmap_id=mindmap_id,
                title=title.strip(),
                due_date=due_date,
                reminder_note=reminder_note.strip(),
            )
            session.add(r)
            session.flush()
            return ReviewScheduleItem(
                id=r.id,
                title=r.title,
                due_date_text=r.due_date.astimezone().strftime("%d/%m/%Y"),
                is_completed=r.is_completed,
                reminder_note=r.reminder_note,
                question_id=r.question_id,
                mindmap_id=r.mindmap_id,
            )

    def toggle_schedule_done(self, schedule_id: str) -> None:
        with self._db.session_scope() as session:
            r = session.get(ReviewSchedule, schedule_id)
            if r is not None:
                r.is_completed = not r.is_completed
                session.flush()

    def delete_schedule(self, schedule_id: str) -> None:
        with self._db.session_scope() as session:
            r = session.get(ReviewSchedule, schedule_id)
            if r is not None:
                session.delete(r)
