"""Global search repository across study entities."""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from study_map_studio.models.course import Course
from study_map_studio.models.document import Document
from study_map_studio.models.mindmap import Mindmap
from study_map_studio.models.mindmap_node import MindmapNode
from study_map_studio.models.outline import OutlineSet
from study_map_studio.models.question import Question
from study_map_studio.models.study import Flashcard
from study_map_studio.models.subject import Subject
from study_map_studio.models.topic import Topic


class SearchRepository:
    def fetch_workspace_entities(self, session: Session, workspace_id: str) -> dict[str, list]:
        subjects = list(
            session.scalars(select(Subject).where(Subject.workspace_id == workspace_id))
        )
        subject_ids = [s.id for s in subjects]
        courses = (
            list(session.scalars(select(Course).where(Course.subject_id.in_(subject_ids))))
            if subject_ids
            else []
        )
        topics = (
            list(session.scalars(select(Topic).where(Topic.subject_id.in_(subject_ids))))
            if subject_ids
            else []
        )
        outlines = (
            list(session.scalars(select(OutlineSet).where(OutlineSet.subject_id.in_(subject_ids))))
            if subject_ids
            else []
        )
        outline_ids = [o.id for o in outlines]
        questions = (
            list(session.scalars(select(Question).where(Question.outline_set_id.in_(outline_ids))))
            if outline_ids
            else []
        )
        mindmaps = list(
            session.scalars(select(Mindmap).where(Mindmap.workspace_id == workspace_id))
        )
        mindmap_ids = [m.id for m in mindmaps]
        nodes = (
            list(session.scalars(select(MindmapNode).where(MindmapNode.mindmap_id.in_(mindmap_ids))))
            if mindmap_ids
            else []
        )
        documents = list(
            session.scalars(select(Document).where(Document.workspace_id == workspace_id))
        )
        flashcards = list(
            session.scalars(select(Flashcard).where(Flashcard.workspace_id == workspace_id))
        )
        return {
            "subjects": subjects,
            "courses": courses,
            "topics": topics,
            "outlines": outlines,
            "questions": questions,
            "mindmaps": mindmaps,
            "nodes": nodes,
            "documents": documents,
            "flashcards": flashcards,
        }
