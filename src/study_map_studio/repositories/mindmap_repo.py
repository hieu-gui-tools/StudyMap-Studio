"""Mindmap, MindmapNode, MindmapVersion, MindmapViewState, MindmapSource data access."""

from __future__ import annotations

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from study_map_studio.models.mindmap import (
    Mindmap,
    MindmapSource,
    MindmapVersion,
    MindmapViewState,
)
from study_map_studio.models.mindmap_node import MindmapNode
from study_map_studio.models.outline import OutlineSet
from study_map_studio.models.question import Question


class MindmapRepository:
    def get_mindmap(self, session: Session, mindmap_id: str) -> Mindmap | None:
        return session.get(Mindmap, mindmap_id)

    def get_by_question_id(self, session: Session, question_id: str) -> Mindmap | None:
        stmt = (
            select(Mindmap)
            .where(Mindmap.question_id == question_id)
            .order_by(Mindmap.updated_at.desc())
            .limit(1)
        )
        return session.scalar(stmt)

    def list_mindmaps(
        self,
        session: Session,
        workspace_id: str,
        subject_id: str | None = None,
        topic_id: str | None = None,
        outline_set_id: str | None = None,
        starred_only: bool = False,
    ) -> list[Mindmap]:
        stmt = select(Mindmap).where(Mindmap.workspace_id == workspace_id)
        if subject_id:
            stmt = stmt.where(Mindmap.subject_id == subject_id)
        if topic_id:
            outline_q_ids = (
                select(Question.id)
                .join(OutlineSet, Question.outline_set_id == OutlineSet.id)
                .where(OutlineSet.topic_id == topic_id)
            )
            stmt = stmt.where(
                or_(
                    Mindmap.topic_id == topic_id,
                    Mindmap.question_id.in_(outline_q_ids),
                )
            )
        if outline_set_id:
            q_ids_in_outline = select(Question.id).where(
                Question.outline_set_id == outline_set_id
            )
            stmt = stmt.where(Mindmap.question_id.in_(q_ids_in_outline))
        if starred_only:
            fav_q_ids = select(Question.id).where(Question.is_favorite.is_(True))
            bm_root_ids = select(MindmapNode.id).where(MindmapNode.is_bookmarked.is_(True))
            stmt = stmt.where(
                or_(
                    Mindmap.question_id.in_(fav_q_ids),
                    Mindmap.root_node_id.in_(bm_root_ids),
                )
            )
        stmt = stmt.order_by(Mindmap.updated_at.desc())
        return list(session.scalars(stmt))

    def list_nodes(self, session: Session, mindmap_id: str) -> list[MindmapNode]:
        stmt = (
            select(MindmapNode)
            .where(MindmapNode.mindmap_id == mindmap_id)
            .order_by(MindmapNode.depth, MindmapNode.sort_order, MindmapNode.created_at)
        )
        return list(session.scalars(stmt))

    def count_children_map(self, session: Session, mindmap_id: str) -> dict[str, int]:
        """Compute exact child counts directly from database rows."""
        stmt = (
            select(MindmapNode.parent_id, func.count(MindmapNode.id))
            .where(MindmapNode.mindmap_id == mindmap_id, MindmapNode.parent_id.is_not(None))
            .group_by(MindmapNode.parent_id)
        )
        return {parent_id: int(count) for parent_id, count in session.execute(stmt).all()}

    def get_view_state(self, session: Session, mindmap_id: str) -> MindmapViewState | None:
        stmt = select(MindmapViewState).where(MindmapViewState.mindmap_id == mindmap_id)
        return session.scalar(stmt)

    def list_sources(self, session: Session, mindmap_id: str) -> list[MindmapSource]:
        stmt = (
            select(MindmapSource)
            .where(MindmapSource.mindmap_id == mindmap_id)
            .order_by(MindmapSource.created_at)
        )
        return list(session.scalars(stmt))

    def list_versions(self, session: Session, mindmap_id: str) -> list[MindmapVersion]:
        stmt = (
            select(MindmapVersion)
            .where(MindmapVersion.mindmap_id == mindmap_id)
            .order_by(MindmapVersion.version_number.desc())
        )
        return list(session.scalars(stmt))

    def next_version_number(self, session: Session, mindmap_id: str) -> int:
        val = session.scalar(
            select(func.max(MindmapVersion.version_number)).where(
                MindmapVersion.mindmap_id == mindmap_id
            )
        )
        return (val if val is not None else 0) + 1
