"""StudyModeService: Progressive Learning, Hide & Reveal, Active Recall, Sessions & Ratings."""

from __future__ import annotations

from dataclasses import dataclass

from sqlalchemy import select

from study_map_studio.core.constants import QuestionStatus
from study_map_studio.database.base import utc_now
from study_map_studio.database.database import DatabaseManager
from study_map_studio.models.mindmap import Mindmap
from study_map_studio.models.question import Question
from study_map_studio.models.study import StudyProgress, StudySession


@dataclass(slots=True)
class NodeStudyRating:
    node_id: str
    rating: str
    review_count: int


class StudyModeService:
    def __init__(self, db: DatabaseManager) -> None:
        self._db = db

    def start_session(
        self,
        workspace_id: str,
        mindmap_id: str,
        *,
        mode: str = "progressive",
    ) -> str:
        with self._db.session_scope() as session:
            mm = session.get(Mindmap, mindmap_id)
            q_id = mm.question_id if mm else None
            if q_id:
                q = session.get(Question, q_id)
                if q and q.status in (QuestionStatus.DRAFT.value, QuestionStatus.READY.value):
                    q.status = QuestionStatus.STUDYING.value
                    q.last_studied_at = utc_now()
            ss = StudySession(
                workspace_id=workspace_id,
                mindmap_id=mindmap_id,
                question_id=q_id,
                mode=mode,
                duration_seconds=0,
                nodes_reviewed=0,
            )
            session.add(ss)
            session.flush()
            return ss.id

    def end_session(
        self, session_id: str, *, duration_seconds: int, nodes_reviewed: int
    ) -> None:
        with self._db.session_scope() as session:
            ss = session.get(StudySession, session_id)
            if ss is None:
                return
            ss.duration_seconds = max(0, int(duration_seconds))
            ss.nodes_reviewed = max(0, int(nodes_reviewed))
            ss.ended_at = utc_now()
            session.flush()

    def rate_node(self, mindmap_id: str, node_id: str, rating: str) -> NodeStudyRating:
        """Record self-rating: not_remembered | partial | remembered | needs_review."""
        with self._db.session_scope() as session:
            row = session.scalar(
                select(StudyProgress).where(
                    StudyProgress.mindmap_id == mindmap_id,
                    StudyProgress.node_id == node_id,
                )
            )
            now = utc_now()
            if row is None:
                row = StudyProgress(
                    mindmap_id=mindmap_id,
                    node_id=node_id,
                    rating=rating,
                    review_count=1,
                    last_reviewed_at=now,
                )
                session.add(row)
            else:
                row.rating = rating
                row.review_count += 1
                row.last_reviewed_at = now
            session.flush()

            # Sync linked Question status cleanly based on node mastery
            mm = session.get(Mindmap, mindmap_id)
            if mm and mm.question_id:
                q = session.get(Question, mm.question_id)
                if q is not None:
                    q.last_studied_at = now
                    if rating == "needs_review":
                        q.status = QuestionStatus.REVIEWED.value
                    elif rating == "remembered":
                        all_prog = list(
                            session.scalars(
                                select(StudyProgress).where(StudyProgress.mindmap_id == mindmap_id)
                            )
                        )
                        if all_prog and all(p.rating == "remembered" for p in all_prog):
                            q.status = QuestionStatus.MASTERED.value
                        else:
                            q.status = QuestionStatus.STUDYING.value
                    else:
                        q.status = QuestionStatus.STUDYING.value
            session.flush()
            return NodeStudyRating(
                node_id=row.node_id,
                rating=row.rating,
                review_count=row.review_count,
            )

    def get_mindmap_ratings(self, mindmap_id: str) -> dict[str, str]:
        with self._db.session_scope() as session:
            rows = session.scalars(
                select(StudyProgress).where(StudyProgress.mindmap_id == mindmap_id)
            )
            return {r.node_id: r.rating for r in rows}
