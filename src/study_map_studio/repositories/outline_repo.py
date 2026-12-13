"""OutlineSet and Question data access."""

from __future__ import annotations

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from study_map_studio.models.outline import OutlineSet
from study_map_studio.models.question import Question
from study_map_studio.models.subject import Subject


class OutlineRepository:
    def list_outlines(
        self, session: Session, workspace_id: str, subject_id: str | None = None
    ) -> list[OutlineSet]:
        stmt = (
            select(OutlineSet)
            .join(Subject, OutlineSet.subject_id == Subject.id)
            .where(Subject.workspace_id == workspace_id)
        )
        if subject_id:
            stmt = stmt.where(OutlineSet.subject_id == subject_id)
        stmt = stmt.order_by(OutlineSet.sort_order, OutlineSet.created_at)
        return list(session.scalars(stmt))

    def get_outline(self, session: Session, outline_set_id: str) -> OutlineSet | None:
        return session.get(OutlineSet, outline_set_id)

    def next_outline_order(self, session: Session, subject_id: str) -> int:
        val = session.scalar(
            select(func.max(OutlineSet.sort_order)).where(OutlineSet.subject_id == subject_id)
        )
        return (val if val is not None else -1) + 1

    def list_questions(self, session: Session, outline_set_id: str) -> list[Question]:
        stmt = (
            select(Question)
            .where(Question.outline_set_id == outline_set_id)
            .order_by(Question.order_index, Question.created_at)
        )
        return list(session.scalars(stmt))

    def get_question(self, session: Session, question_id: str) -> Question | None:
        return session.get(Question, question_id)

    def next_question_order(self, session: Session, outline_set_id: str) -> int:
        val = session.scalar(
            select(func.max(Question.order_index)).where(
                Question.outline_set_id == outline_set_id
            )
        )
        return (val if val is not None else 0) + 1
