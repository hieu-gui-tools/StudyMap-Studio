"""Subject, Course, and Topic business service."""

from __future__ import annotations

from dataclasses import dataclass

from sqlalchemy import func, select

from study_map_studio.core.constants import QuestionStatus
from study_map_studio.core.exceptions import NotFoundError, ValidationError
from study_map_studio.database.database import DatabaseManager
from study_map_studio.models.course import Course
from study_map_studio.models.mindmap import Mindmap
from study_map_studio.models.outline import OutlineSet
from study_map_studio.models.question import Question
from study_map_studio.models.subject import Subject
from study_map_studio.models.topic import Topic
from study_map_studio.repositories.subject_repo import SubjectRepository
from study_map_studio.repositories.workspace_repo import WorkspaceRepository


@dataclass(slots=True)
class TopicFilterItem:
    id: str
    subject_id: str
    subject_name: str
    course_id: str | None
    name: str


@dataclass(slots=True)
class SubjectOverview:
    id: str
    workspace_id: str
    name: str
    code: str
    description: str
    icon: str
    color: str
    sort_order: int
    is_archived: bool
    course_count: int
    topic_count: int
    outline_count: int
    question_count: int
    mindmap_count: int
    mastered_count: int


class SubjectService:
    def __init__(self, db: DatabaseManager) -> None:
        self._db = db
        self._repo = SubjectRepository()
        self._ws_repo = WorkspaceRepository()

    def list_subject_overviews(
        self, workspace_id: str, include_archived: bool = False
    ) -> list[SubjectOverview]:
        with self._db.session_scope() as session:
            subjects = self._repo.list_subjects(
                session, workspace_id, include_archived=include_archived
            )
            overviews: list[SubjectOverview] = []
            for subj in subjects:
                course_cnt = (
                    session.scalar(
                        select(func.count(Course.id)).where(Course.subject_id == subj.id)
                    )
                    or 0
                )
                topic_cnt = (
                    session.scalar(select(func.count(Topic.id)).where(Topic.subject_id == subj.id))
                    or 0
                )
                outline_ids = list(
                    session.scalars(
                        select(OutlineSet.id).where(OutlineSet.subject_id == subj.id)
                    )
                )
                outline_cnt = len(outline_ids)
                if outline_ids:
                    q_cnt = (
                        session.scalar(
                            select(func.count(Question.id)).where(
                                Question.outline_set_id.in_(outline_ids)
                            )
                        )
                        or 0
                    )
                    mastered_cnt = (
                        session.scalar(
                            select(func.count(Question.id)).where(
                                Question.outline_set_id.in_(outline_ids),
                                Question.status == QuestionStatus.MASTERED.value,
                            )
                        )
                        or 0
                    )
                else:
                    q_cnt = 0
                    mastered_cnt = 0

                mm_cnt = (
                    session.scalar(
                        select(func.count(Mindmap.id)).where(Mindmap.subject_id == subj.id)
                    )
                    or 0
                )
                overviews.append(
                    SubjectOverview(
                        id=subj.id,
                        workspace_id=subj.workspace_id,
                        name=subj.name,
                        code=subj.code,
                        description=subj.description,
                        icon=subj.icon,
                        color=subj.color,
                        sort_order=subj.sort_order,
                        is_archived=subj.is_archived,
                        course_count=int(course_cnt),
                        topic_count=int(topic_cnt),
                        outline_count=int(outline_cnt),
                        question_count=int(q_cnt),
                        mindmap_count=int(mm_cnt),
                        mastered_count=int(mastered_cnt),
                    )
                )
            return overviews

    def create_subject(
        self,
        workspace_id: str,
        name: str,
        *,
        code: str = "",
        description: str = "",
        icon: str = "📘",
        color: str = "#0B6E8C",
    ) -> Subject:
        cleaned = name.strip()
        if not cleaned:
            raise ValidationError("Tên môn học không được để trống.")
        with self._db.session_scope() as session:
            order = self._repo.next_subject_order(session, workspace_id)
            subj = Subject(
                workspace_id=workspace_id,
                name=cleaned,
                code=code.strip(),
                description=description.strip(),
                icon=icon or "📘",
                color=color or "#0B6E8C",
                sort_order=order,
            )
            session.add(subj)
            session.flush()
            self._ws_repo.add_audit_log(session, "create", "subject", subj.id, subj.name)
            return subj

    def update_subject(
        self,
        subject_id: str,
        *,
        name: str,
        code: str = "",
        description: str = "",
        icon: str = "📘",
        color: str = "#0B6E8C",
    ) -> Subject:
        cleaned = name.strip()
        if not cleaned:
            raise ValidationError("Tên môn học không được để trống.")
        with self._db.session_scope() as session:
            subj = self._repo.get_subject(session, subject_id)
            if subj is None:
                raise NotFoundError("Không tìm thấy môn học.")
            subj.name = cleaned
            subj.code = code.strip()
            subj.description = description.strip()
            subj.icon = icon or "📘"
            subj.color = color or "#0B6E8C"
            session.flush()
            return subj

    def toggle_archive_subject(self, subject_id: str, archived: bool) -> Subject:
        with self._db.session_scope() as session:
            subj = self._repo.get_subject(session, subject_id)
            if subj is None:
                raise NotFoundError("Không tìm thấy môn học.")
            subj.is_archived = archived
            session.flush()
            return subj

    def delete_subject(self, subject_id: str) -> None:
        with self._db.session_scope() as session:
            subj = self._repo.get_subject(session, subject_id)
            if subj is None:
                raise NotFoundError("Không tìm thấy môn học.")
            self._ws_repo.add_audit_log(session, "delete", "subject", subj.id, subj.name)
            session.delete(subj)

    def reorder_subjects(self, ordered_subject_ids: list[str]) -> None:
        with self._db.session_scope() as session:
            for idx, sid in enumerate(ordered_subject_ids):
                subj = self._repo.get_subject(session, sid)
                if subj is not None:
                    subj.sort_order = idx
            session.flush()

    # --- Courses ---
    def list_courses(self, subject_id: str) -> list[Course]:
        with self._db.session_scope() as session:
            return self._repo.list_courses(session, subject_id)

    def create_course(self, subject_id: str, name: str, description: str = "") -> Course:
        cleaned = name.strip()
        if not cleaned:
            raise ValidationError("Tên học phần không được để trống.")
        with self._db.session_scope() as session:
            if self._repo.get_subject(session, subject_id) is None:
                raise NotFoundError("Môn học không tồn tại.")
            order = self._repo.next_course_order(session, subject_id)
            course = Course(
                subject_id=subject_id,
                name=cleaned,
                description=description.strip(),
                sort_order=order,
            )
            session.add(course)
            session.flush()
            return course

    def update_course(self, course_id: str, name: str, description: str = "") -> Course:
        cleaned = name.strip()
        if not cleaned:
            raise ValidationError("Tên học phần không được để trống.")
        with self._db.session_scope() as session:
            course = self._repo.get_course(session, course_id)
            if course is None:
                raise NotFoundError("Không tìm thấy học phần.")
            course.name = cleaned
            course.description = description.strip()
            session.flush()
            return course

    def delete_course(self, course_id: str) -> None:
        with self._db.session_scope() as session:
            course = self._repo.get_course(session, course_id)
            if course is None:
                raise NotFoundError("Không tìm thấy học phần.")
            session.delete(course)

    # --- Topics ---
    def list_workspace_topics(
        self, workspace_id: str, subject_id: str | None = None
    ) -> list[TopicFilterItem]:
        """List non-archived workspace topics across subjects for filter dropdowns."""
        with self._db.session_scope() as session:
            stmt = (
                select(Topic, Subject.name)
                .join(Subject, Topic.subject_id == Subject.id)
                .where(
                    Subject.workspace_id == workspace_id,
                    Subject.is_archived.is_(False),
                )
            )
            if subject_id:
                stmt = stmt.where(Topic.subject_id == subject_id)
            stmt = stmt.order_by(Subject.sort_order, Topic.sort_order, Topic.created_at)
            return [
                TopicFilterItem(
                    id=t.id,
                    subject_id=t.subject_id,
                    subject_name=subj_name,
                    course_id=t.course_id,
                    name=t.name,
                )
                for t, subj_name in session.execute(stmt).all()
            ]

    def list_topics(self, subject_id: str, course_id: str | None = None) -> list[Topic]:
        with self._db.session_scope() as session:
            return self._repo.list_topics(session, subject_id, course_id=course_id)

    def create_topic(
        self,
        subject_id: str,
        name: str,
        *,
        course_id: str | None = None,
        description: str = "",
    ) -> Topic:
        cleaned = name.strip()
        if not cleaned:
            raise ValidationError("Tên chủ đề không được để trống.")
        with self._db.session_scope() as session:
            if self._repo.get_subject(session, subject_id) is None:
                raise NotFoundError("Môn học không tồn tại.")
            if course_id and self._repo.get_course(session, course_id) is None:
                raise NotFoundError("Học phần không tồn tại.")
            order = self._repo.next_topic_order(session, subject_id)
            topic = Topic(
                subject_id=subject_id,
                course_id=course_id,
                name=cleaned,
                description=description.strip(),
                sort_order=order,
            )
            session.add(topic)
            session.flush()
            return topic

    def update_topic(self, topic_id: str, name: str, description: str = "") -> Topic:
        cleaned = name.strip()
        if not cleaned:
            raise ValidationError("Tên chủ đề không được để trống.")
        with self._db.session_scope() as session:
            topic = self._repo.get_topic(session, topic_id)
            if topic is None:
                raise NotFoundError("Không tìm thấy chủ đề.")
            topic.name = cleaned
            topic.description = description.strip()
            session.flush()
            return topic

    def delete_topic(self, topic_id: str) -> None:
        with self._db.session_scope() as session:
            topic = self._repo.get_topic(session, topic_id)
            if topic is None:
                raise NotFoundError("Không tìm thấy chủ đề.")
            session.delete(topic)
