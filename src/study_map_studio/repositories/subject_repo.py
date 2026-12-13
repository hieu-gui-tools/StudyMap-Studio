"""Subject, Course, and Topic data access."""

from __future__ import annotations

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from study_map_studio.models.course import Course
from study_map_studio.models.subject import Subject
from study_map_studio.models.topic import Topic


class SubjectRepository:
    def list_subjects(
        self, session: Session, workspace_id: str, include_archived: bool = False
    ) -> list[Subject]:
        stmt = select(Subject).where(Subject.workspace_id == workspace_id)
        if not include_archived:
            stmt = stmt.where(Subject.is_archived.is_(False))
        stmt = stmt.order_by(Subject.sort_order, Subject.created_at)
        return list(session.scalars(stmt))

    def get_subject(self, session: Session, subject_id: str) -> Subject | None:
        return session.get(Subject, subject_id)

    def next_subject_order(self, session: Session, workspace_id: str) -> int:
        val = session.scalar(
            select(func.max(Subject.sort_order)).where(Subject.workspace_id == workspace_id)
        )
        return (val if val is not None else -1) + 1

    def list_courses(self, session: Session, subject_id: str) -> list[Course]:
        stmt = (
            select(Course)
            .where(Course.subject_id == subject_id)
            .order_by(Course.sort_order, Course.created_at)
        )
        return list(session.scalars(stmt))

    def get_course(self, session: Session, course_id: str) -> Course | None:
        return session.get(Course, course_id)

    def next_course_order(self, session: Session, subject_id: str) -> int:
        val = session.scalar(
            select(func.max(Course.sort_order)).where(Course.subject_id == subject_id)
        )
        return (val if val is not None else -1) + 1

    def list_topics(
        self, session: Session, subject_id: str, course_id: str | None = None
    ) -> list[Topic]:
        stmt = select(Topic).where(Topic.subject_id == subject_id)
        if course_id is not None:
            stmt = stmt.where(Topic.course_id == course_id)
        stmt = stmt.order_by(Topic.sort_order, Topic.created_at)
        return list(session.scalars(stmt))

    def get_topic(self, session: Session, topic_id: str) -> Topic | None:
        return session.get(Topic, topic_id)

    def next_topic_order(self, session: Session, subject_id: str) -> int:
        val = session.scalar(
            select(func.max(Topic.sort_order)).where(Topic.subject_id == subject_id)
        )
        return (val if val is not None else -1) + 1
