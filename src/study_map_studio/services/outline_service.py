"""OutlineSet and Question management service."""

from __future__ import annotations

from dataclasses import dataclass

from sqlalchemy import func, select

from study_map_studio.core.constants import QuestionStatus
from study_map_studio.core.exceptions import NotFoundError, ValidationError
from study_map_studio.database.base import utc_now
from study_map_studio.database.database import DatabaseManager
from study_map_studio.models.mindmap import Mindmap
from study_map_studio.models.outline import OutlineSet
from study_map_studio.models.question import Question
from study_map_studio.models.subject import Subject
from study_map_studio.repositories.outline_repo import OutlineRepository
from study_map_studio.repositories.subject_repo import SubjectRepository
from study_map_studio.utils.text import normalize_vi_search, parse_bulk_questions


@dataclass(slots=True)
class OutlineListItem:
    id: str
    subject_id: str
    subject_name: str
    subject_icon: str
    course_id: str | None
    topic_id: str | None
    title: str
    description: str
    question_count: int
    mindmap_count: int


@dataclass(slots=True)
class QuestionRowItem:
    id: str
    outline_set_id: str
    order_index: int
    question_number: str
    title: str
    content: str
    status: str
    notes: str
    is_favorite: bool
    mindmap_id: str | None
    last_studied_text: str


@dataclass(slots=True)
class OutlineKPI:
    total: int
    with_mindmap: int
    without_mindmap: int
    studied: int
    needs_review: int


class OutlineService:
    def __init__(self, db: DatabaseManager) -> None:
        self._db = db
        self._repo = OutlineRepository()
        self._subj_repo = SubjectRepository()

    def list_outlines(
        self, workspace_id: str, subject_id: str | None = None
    ) -> list[OutlineListItem]:
        with self._db.session_scope() as session:
            outlines = self._repo.list_outlines(session, workspace_id, subject_id=subject_id)
            subj_map = {
                s.id: s for s in self._subj_repo.list_subjects(session, workspace_id, True)
            }
            items: list[OutlineListItem] = []
            for o in outlines:
                q_ids = list(
                    session.scalars(select(Question.id).where(Question.outline_set_id == o.id))
                )
                mm_cnt = (
                    session.scalar(
                        select(func.count(func.distinct(Mindmap.question_id))).where(
                            Mindmap.question_id.in_(q_ids)
                        )
                    )
                    or 0
                    if q_ids
                    else 0
                )
                subj = subj_map.get(o.subject_id)
                items.append(
                    OutlineListItem(
                        id=o.id,
                        subject_id=o.subject_id,
                        subject_name=subj.name if subj else "",
                        subject_icon=subj.icon if subj else "📘",
                        course_id=o.course_id,
                        topic_id=o.topic_id,
                        title=o.title,
                        description=o.description,
                        question_count=len(q_ids),
                        mindmap_count=int(mm_cnt),
                    )
                )
            return items

    def create_outline(
        self,
        subject_id: str,
        title: str,
        *,
        course_id: str | None = None,
        topic_id: str | None = None,
        description: str = "",
    ) -> OutlineSet:
        cleaned = title.strip()
        if not cleaned:
            raise ValidationError("Tên bộ đề cương không được để trống.")
        with self._db.session_scope() as session:
            if session.get(Subject, subject_id) is None:
                raise NotFoundError("Không tìm thấy môn học.")
            order = self._repo.next_outline_order(session, subject_id)
            outline = OutlineSet(
                subject_id=subject_id,
                course_id=course_id,
                topic_id=topic_id,
                title=cleaned,
                description=description.strip(),
                sort_order=order,
            )
            session.add(outline)
            session.flush()
            return outline

    def update_outline(self, outline_set_id: str, title: str, description: str = "") -> OutlineSet:
        cleaned = title.strip()
        if not cleaned:
            raise ValidationError("Tên bộ đề cương không được để trống.")
        with self._db.session_scope() as session:
            outline = self._repo.get_outline(session, outline_set_id)
            if outline is None:
                raise NotFoundError("Không tìm thấy bộ đề cương.")
            outline.title = cleaned
            outline.description = description.strip()
            session.flush()
            return outline

    def delete_outline(self, outline_set_id: str) -> None:
        with self._db.session_scope() as session:
            outline = self._repo.get_outline(session, outline_set_id)
            if outline is None:
                raise NotFoundError("Không tìm thấy bộ đề cương.")
            session.delete(outline)

    def get_outline_questions(
        self,
        outline_set_id: str,
        *,
        search_query: str = "",
        status_filter: str = "all",
    ) -> tuple[list[QuestionRowItem], OutlineKPI]:
        with self._db.session_scope() as session:
            questions = self._repo.list_questions(session, outline_set_id)
            q_ids = [q.id for q in questions]
            mm_by_q: dict[str, str] = {}
            if q_ids:
                for qid, mid in session.execute(
                    select(Mindmap.question_id, Mindmap.id)
                    .where(Mindmap.question_id.in_(q_ids))
                    .order_by(Mindmap.updated_at.desc())
                ).all():
                    if qid and qid not in mm_by_q:
                        mm_by_q[qid] = mid

            with_mm = sum(1 for q in questions if q.id in mm_by_q)
            studied = sum(
                1
                for q in questions
                if q.status in (QuestionStatus.STUDYING.value, QuestionStatus.MASTERED.value)
            )
            needs_review = sum(1 for q in questions if q.status == QuestionStatus.REVIEWED.value)
            kpi = OutlineKPI(
                total=len(questions),
                with_mindmap=with_mm,
                without_mindmap=len(questions) - with_mm,
                studied=studied,
                needs_review=needs_review,
            )

            norm_q = normalize_vi_search(search_query)
            filtered: list[QuestionRowItem] = []
            for q in questions:
                if status_filter != "all" and q.status != status_filter:
                    continue
                if norm_q:
                    hay = normalize_vi_search(
                        f"{q.question_number} {q.title} {q.content} {q.notes}"
                    )
                    if norm_q not in hay:
                        continue
                ts = (
                    q.last_studied_at.astimezone().strftime("%d/%m/%Y %H:%M")
                    if q.last_studied_at
                    else "Chưa học"
                )
                filtered.append(
                    QuestionRowItem(
                        id=q.id,
                        outline_set_id=q.outline_set_id,
                        order_index=q.order_index,
                        question_number=q.question_number,
                        title=q.title,
                        content=q.content,
                        status=q.status,
                        notes=q.notes,
                        is_favorite=q.is_favorite,
                        mindmap_id=mm_by_q.get(q.id),
                        last_studied_text=ts,
                    )
                )
            return filtered, kpi

    def add_question(
        self,
        outline_set_id: str,
        title: str,
        *,
        content: str = "",
        question_number: str = "",
        notes: str = "",
    ) -> Question:
        cleaned = title.strip()
        if not cleaned:
            raise ValidationError("Nội dung câu hỏi không được để trống.")
        with self._db.session_scope() as session:
            if self._repo.get_outline(session, outline_set_id) is None:
                raise NotFoundError("Không tìm thấy bộ đề cương.")
            next_idx = self._repo.next_question_order(session, outline_set_id)
            q_num = question_number.strip() or f"Câu {next_idx:02d}"
            q = Question(
                outline_set_id=outline_set_id,
                order_index=next_idx,
                question_number=q_num,
                title=cleaned,
                content=content.strip() or cleaned,
                status=QuestionStatus.NO_MINDMAP.value,
                notes=notes.strip(),
            )
            session.add(q)
            session.flush()
            return q

    def bulk_add_questions(self, outline_set_id: str, raw_text: str) -> list[Question]:
        with self._db.session_scope() as session:
            if self._repo.get_outline(session, outline_set_id) is None:
                raise NotFoundError("Không tìm thấy bộ đề cương.")
            next_idx = self._repo.next_question_order(session, outline_set_id)
            parsed = parse_bulk_questions(raw_text, start_index=next_idx)
            if not parsed:
                raise ValidationError("Không có câu hỏi hợp lệ nào được tìm thấy.")
            created: list[Question] = []
            for offset, item in enumerate(parsed):
                q = Question(
                    outline_set_id=outline_set_id,
                    order_index=next_idx + offset,
                    question_number=item.question_number,
                    title=item.title,
                    content=item.content,
                    status=QuestionStatus.NO_MINDMAP.value,
                )
                session.add(q)
                created.append(q)
            session.flush()
            return created

    def update_question(
        self,
        question_id: str,
        *,
        question_number: str | None = None,
        title: str | None = None,
        content: str | None = None,
        status: str | None = None,
        notes: str | None = None,
        is_favorite: bool | None = None,
    ) -> Question:
        with self._db.session_scope() as session:
            q = self._repo.get_question(session, question_id)
            if q is None:
                raise NotFoundError("Không tìm thấy câu hỏi.")
            if question_number is not None:
                q.question_number = question_number.strip() or q.question_number
            if title is not None:
                cleaned = title.strip()
                if not cleaned:
                    raise ValidationError("Tiêu đề câu hỏi không được để trống.")
                q.title = cleaned
            if content is not None:
                q.content = content.strip()
            if status is not None:
                q.status = status
                if status in (
                    QuestionStatus.STUDYING.value,
                    QuestionStatus.REVIEWED.value,
                    QuestionStatus.MASTERED.value,
                ):
                    q.last_studied_at = utc_now()
            if notes is not None:
                q.notes = notes
            if is_favorite is not None:
                q.is_favorite = is_favorite
            session.flush()
            return q

    def delete_question(self, question_id: str) -> None:
        with self._db.session_scope() as session:
            q = self._repo.get_question(session, question_id)
            if q is None:
                raise NotFoundError("Không tìm thấy câu hỏi.")
            session.delete(q)

    def reorder_questions(self, outline_set_id: str, ordered_question_ids: list[str]) -> None:
        with self._db.session_scope() as session:
            for idx, qid in enumerate(ordered_question_ids, start=1):
                q = self._repo.get_question(session, qid)
                if q is not None and q.outline_set_id == outline_set_id:
                    q.order_index = idx
            session.flush()

    def renumber_questions(self, outline_set_id: str) -> None:
        with self._db.session_scope() as session:
            questions = self._repo.list_questions(session, outline_set_id)
            for idx, q in enumerate(questions, start=1):
                q.order_index = idx
                q.question_number = f"Câu {idx:02d}"
            session.flush()
