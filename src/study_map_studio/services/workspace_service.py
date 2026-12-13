"""Workspace management and live Dashboard aggregation service."""

from __future__ import annotations

import json
import zipfile
from dataclasses import dataclass
from pathlib import Path

from sqlalchemy import func, select

from study_map_studio.core.constants import QuestionStatus
from study_map_studio.core.exceptions import NotFoundError, ValidationError
from study_map_studio.database.base import new_uuid
from study_map_studio.database.database import DatabaseManager
from study_map_studio.models.course import Course
from study_map_studio.models.mindmap import Mindmap, MindmapViewState
from study_map_studio.models.mindmap_node import MindmapNode
from study_map_studio.models.outline import OutlineSet
from study_map_studio.models.question import Question
from study_map_studio.models.subject import Subject
from study_map_studio.models.topic import Topic
from study_map_studio.models.workspace import Workspace
from study_map_studio.repositories.workspace_repo import WorkspaceRepository


@dataclass(slots=True)
class DashboardSummary:
    workspace_id: str
    workspace_name: str
    total_subjects: int
    total_courses: int
    total_topics: int
    total_outlines: int
    total_questions: int
    total_mindmaps: int
    mastered_questions: int
    needs_review_questions: int


@dataclass(slots=True)
class RecentMindmapItem:
    mindmap_id: str
    title: str
    subject_name: str
    node_count: int
    status: str
    updated_at_text: str


class WorkspaceService:
    def __init__(self, db: DatabaseManager) -> None:
        self._db = db
        self._repo = WorkspaceRepository()

    def ensure_default_workspace(self, preferred_id: str | None = None) -> Workspace:
        with self._db.session_scope() as session:
            if preferred_id:
                ws = self._repo.get_by_id(session, preferred_id)
                if ws is not None:
                    return ws
            ws = self._repo.get_default(session)
            if ws is not None:
                return ws
            ws = self._repo.create(
                session,
                name="Không gian học tập chính",
                description="Không gian tổ chức đề cương và sơ đồ tư duy học tập",
                is_default=True,
            )
            self._repo.add_audit_log(
                session, "create", "workspace", ws.id, f"Khởi tạo workspace: {ws.name}"
            )
            return ws

    def list_workspaces(self) -> list[Workspace]:
        with self._db.session_scope() as session:
            return self._repo.list_all(session)

    def create_workspace(self, name: str, description: str = "") -> Workspace:
        cleaned = name.strip()
        if not cleaned:
            raise ValidationError("Tên không gian học tập không được để trống.")
        with self._db.session_scope() as session:
            ws = self._repo.create(session, name=cleaned, description=description.strip())
            self._repo.add_audit_log(session, "create", "workspace", ws.id, ws.name)
            return ws

    def rename_workspace(self, workspace_id: str, new_name: str) -> Workspace:
        cleaned = new_name.strip()
        if not cleaned:
            raise ValidationError("Tên không gian học tập không được để trống.")
        with self._db.session_scope() as session:
            ws = self._repo.get_by_id(session, workspace_id)
            if ws is None:
                raise NotFoundError("Không tìm thấy không gian học tập.")
            ws.name = cleaned
            session.flush()
            return ws

    def delete_workspace(self, workspace_id: str) -> None:
        with self._db.session_scope() as session:
            ws = self._repo.get_by_id(session, workspace_id)
            if ws is None:
                raise NotFoundError("Không tìm thấy không gian học tập.")
            if ws.is_default:
                raise ValidationError("Không thể xóa không gian học tập mặc định.")
            session.delete(ws)

    def export_workspace_package(self, workspace_id: str, dest_zip: Path) -> Path:
        """Export an entire Workspace (Subjects, Courses, Topics, Outlines, Questions, Mindmaps) as .zip."""
        dest = Path(dest_zip)
        dest.parent.mkdir(parents=True, exist_ok=True)
        with self._db.session_scope() as session:
            ws = self._repo.get_by_id(session, workspace_id)
            if ws is None:
                raise NotFoundError("Không tìm thấy workspace.")
            subjects = list(session.scalars(select(Subject).where(Subject.workspace_id == workspace_id)))
            s_ids = [s.id for s in subjects]
            courses = list(session.scalars(select(Course).where(Course.subject_id.in_(s_ids)))) if s_ids else []
            topics = list(session.scalars(select(Topic).where(Topic.subject_id.in_(s_ids)))) if s_ids else []
            outlines = list(session.scalars(select(OutlineSet).where(OutlineSet.subject_id.in_(s_ids)))) if s_ids else []
            o_ids = [o.id for o in outlines]
            questions = list(session.scalars(select(Question).where(Question.outline_set_id.in_(o_ids)))) if o_ids else []
            mindmaps = list(session.scalars(select(Mindmap).where(Mindmap.workspace_id == workspace_id)))
            m_ids = [m.id for m in mindmaps]
            nodes = list(session.scalars(select(MindmapNode).where(MindmapNode.mindmap_id.in_(m_ids)))) if m_ids else []

            bundle = {
                "bundle_version": "1.0",
                "workspace": {"name": ws.name, "description": ws.description},
                "subjects": [
                    {
                        "id": s.id,
                        "name": s.name,
                        "code": s.code,
                        "description": s.description,
                        "icon": s.icon,
                        "color": s.color,
                        "sort_order": s.sort_order,
                    }
                    for s in subjects
                ],
                "courses": [
                    {"id": c.id, "subject_id": c.subject_id, "name": c.name, "description": c.description, "sort_order": c.sort_order}
                    for c in courses
                ],
                "topics": [
                    {"id": t.id, "subject_id": t.subject_id, "course_id": t.course_id, "name": t.name, "description": t.description, "sort_order": t.sort_order}
                    for t in topics
                ],
                "outlines": [
                    {"id": o.id, "subject_id": o.subject_id, "course_id": o.course_id, "topic_id": o.topic_id, "title": o.title, "description": o.description, "sort_order": o.sort_order}
                    for o in outlines
                ],
                "questions": [
                    {"id": q.id, "outline_set_id": q.outline_set_id, "order_index": q.order_index, "question_number": q.question_number, "title": q.title, "content": q.content, "status": q.status, "notes": q.notes, "is_favorite": q.is_favorite}
                    for q in questions
                ],
                "mindmaps": [
                    {"id": m.id, "subject_id": m.subject_id, "topic_id": m.topic_id, "question_id": m.question_id, "title": m.title, "description": m.description, "status": m.status, "theme_id": m.theme_id, "layout_mode": m.layout_mode, "connector_style": m.connector_style, "root_node_id": m.root_node_id}
                    for m in mindmaps
                ],
                "nodes": [
                    {"id": n.id, "mindmap_id": n.mindmap_id, "parent_id": n.parent_id, "title": n.title, "summary": n.summary, "detail": n.detail, "keywords_json": n.keywords_json, "notes": n.notes, "sort_order": n.sort_order, "depth": n.depth, "node_type": n.node_type, "color": n.color, "icon": n.icon}
                    for n in nodes
                ],
            }

        with zipfile.ZipFile(dest, "w", compression=zipfile.ZIP_DEFLATED) as zf:
            zf.writestr("workspace_bundle.json", json.dumps(bundle, ensure_ascii=False, indent=2))
        return dest

    def import_workspace_package(self, src_zip: Path) -> Workspace:
        """Import a .zip Workspace package into a brand-new Workspace with fresh UUIDs."""
        src = Path(src_zip)
        if not src.is_file():
            raise NotFoundError("Tệp gói workspace không tồn tại.")
        with zipfile.ZipFile(src, "r") as zf:
            if "workspace_bundle.json" not in zf.namelist():
                raise ValidationError("Tệp zip không chứa workspace_bundle.json hợp lệ.")
            bundle = json.loads(zf.read("workspace_bundle.json").decode("utf-8"))

        ws_meta = bundle.get("workspace", {})
        with self._db.session_scope() as session:
            ws = self._repo.create(
                session,
                name=f"{ws_meta.get('name', 'Workspace nhập')} (Imported)",
                description=str(ws_meta.get("description", "")),
                is_default=False,
            )
            id_map: dict[str, str] = {}

            def mapped(old_id: str | None) -> str | None:
                if not old_id:
                    return None
                return id_map.setdefault(old_id, new_uuid())

            for s in bundle.get("subjects", []):
                session.add(
                    Subject(
                        id=mapped(s["id"]),
                        workspace_id=ws.id,
                        name=s["name"],
                        code=s.get("code", ""),
                        description=s.get("description", ""),
                        icon=s.get("icon", "📘"),
                        color=s.get("color", "#0B6E8C"),
                        sort_order=s.get("sort_order", 0),
                    )
                )
            session.flush()
            for c in bundle.get("courses", []):
                session.add(
                    Course(
                        id=mapped(c["id"]),
                        subject_id=mapped(c["subject_id"]),
                        name=c["name"],
                        description=c.get("description", ""),
                        sort_order=c.get("sort_order", 0),
                    )
                )
            session.flush()
            for t in bundle.get("topics", []):
                session.add(
                    Topic(
                        id=mapped(t["id"]),
                        subject_id=mapped(t["subject_id"]),
                        course_id=mapped(t.get("course_id")),
                        name=t["name"],
                        description=t.get("description", ""),
                        sort_order=t.get("sort_order", 0),
                    )
                )
            session.flush()
            for o in bundle.get("outlines", []):
                session.add(
                    OutlineSet(
                        id=mapped(o["id"]),
                        subject_id=mapped(o["subject_id"]),
                        course_id=mapped(o.get("course_id")),
                        topic_id=mapped(o.get("topic_id")),
                        title=o["title"],
                        description=o.get("description", ""),
                        sort_order=o.get("sort_order", 0),
                    )
                )
            session.flush()
            for q in bundle.get("questions", []):
                session.add(
                    Question(
                        id=mapped(q["id"]),
                        outline_set_id=mapped(q["outline_set_id"]),
                        order_index=q.get("order_index", 1),
                        question_number=q.get("question_number", "Câu 01"),
                        title=q["title"],
                        content=q.get("content", ""),
                        status=q.get("status", "no_mindmap"),
                        notes=q.get("notes", ""),
                        is_favorite=bool(q.get("is_favorite", False)),
                    )
                )
            session.flush()
            for m in bundle.get("mindmaps", []):
                new_mid = mapped(m["id"])
                new_root = mapped(m.get("root_node_id"))
                session.add(
                    Mindmap(
                        id=new_mid,
                        workspace_id=ws.id,
                        subject_id=mapped(m.get("subject_id")),
                        topic_id=mapped(m.get("topic_id")),
                        question_id=mapped(m.get("question_id")),
                        title=m["title"],
                        description=m.get("description", ""),
                        status=m.get("status", "draft"),
                        theme_id=m.get("theme_id", "ocean_blue"),
                        layout_mode=m.get("layout_mode", "auto"),
                        connector_style=m.get("connector_style", "bezier"),
                        root_node_id=new_root,
                    )
                )
                session.flush()
                if new_root:
                    session.add(
                        MindmapViewState(
                            mindmap_id=new_mid,
                            expanded_node_ids_json=json.dumps([new_root]),
                            selected_node_id=new_root,
                            theme_id=m.get("theme_id", "ocean_blue"),
                        )
                    )
            for n in sorted(bundle.get("nodes", []), key=lambda x: x.get("depth", 0)):
                session.add(
                    MindmapNode(
                        id=mapped(n["id"]),
                        mindmap_id=mapped(n["mindmap_id"]),
                        parent_id=mapped(n.get("parent_id")),
                        title=n["title"],
                        summary=n.get("summary", ""),
                        detail=n.get("detail", ""),
                        keywords_json=n.get("keywords_json", "[]"),
                        notes=n.get("notes", ""),
                        sort_order=n.get("sort_order", 0),
                        depth=n.get("depth", 0),
                        node_type=n.get("node_type", "branch"),
                        color=n.get("color"),
                        icon=n.get("icon"),
                    )
                )
            session.flush()
            return ws

    def get_dashboard_summary(self, workspace_id: str) -> DashboardSummary:
        with self._db.session_scope() as session:
            ws = self._repo.get_by_id(session, workspace_id)
            ws_name = ws.name if ws else "Không gian học tập"

            subject_ids = list(
                session.scalars(
                    select(Subject.id).where(
                        Subject.workspace_id == workspace_id,
                        Subject.is_archived.is_(False),
                    )
                )
            )
            total_subjects = len(subject_ids)
            total_courses = (
                session.scalar(
                    select(func.count(Course.id)).where(Course.subject_id.in_(subject_ids))
                )
                or 0
                if subject_ids
                else 0
            )
            total_topics = (
                session.scalar(
                    select(func.count(Topic.id)).where(Topic.subject_id.in_(subject_ids))
                )
                or 0
                if subject_ids
                else 0
            )
            outline_ids = (
                list(
                    session.scalars(
                        select(OutlineSet.id).where(OutlineSet.subject_id.in_(subject_ids))
                    )
                )
                if subject_ids
                else []
            )
            total_outlines = len(outline_ids)

            if outline_ids:
                total_questions = (
                    session.scalar(
                        select(func.count(Question.id)).where(
                            Question.outline_set_id.in_(outline_ids)
                        )
                    )
                    or 0
                )
                mastered_questions = (
                    session.scalar(
                        select(func.count(Question.id)).where(
                            Question.outline_set_id.in_(outline_ids),
                            Question.status == QuestionStatus.MASTERED.value,
                        )
                    )
                    or 0
                )
                needs_review_questions = (
                    session.scalar(
                        select(func.count(Question.id)).where(
                            Question.outline_set_id.in_(outline_ids),
                            Question.status == QuestionStatus.REVIEWED.value,
                        )
                    )
                    or 0
                )
            else:
                total_questions = 0
                mastered_questions = 0
                needs_review_questions = 0

            total_mindmaps = (
                session.scalar(
                    select(func.count(Mindmap.id)).where(Mindmap.workspace_id == workspace_id)
                )
                or 0
            )

            return DashboardSummary(
                workspace_id=workspace_id,
                workspace_name=ws_name,
                total_subjects=int(total_subjects),
                total_courses=int(total_courses),
                total_topics=int(total_topics),
                total_outlines=int(total_outlines),
                total_questions=int(total_questions),
                total_mindmaps=int(total_mindmaps),
                mastered_questions=int(mastered_questions),
                needs_review_questions=int(needs_review_questions),
            )

    def list_recent_mindmaps(self, workspace_id: str, limit: int = 8) -> list[RecentMindmapItem]:
        with self._db.session_scope() as session:
            mindmaps = list(
                session.scalars(
                    select(Mindmap)
                    .where(Mindmap.workspace_id == workspace_id)
                    .order_by(Mindmap.updated_at.desc())
                    .limit(limit)
                )
            )
            subject_map = {
                s.id: s.name
                for s in session.scalars(
                    select(Subject).where(Subject.workspace_id == workspace_id)
                )
            }
            mm_ids = [m.id for m in mindmaps]
            node_counts: dict[str, int] = {}
            if mm_ids:
                rows = session.execute(
                    select(MindmapNode.mindmap_id, func.count(MindmapNode.id))
                    .where(MindmapNode.mindmap_id.in_(mm_ids))
                    .group_by(MindmapNode.mindmap_id)
                ).all()
                node_counts = {mid: int(cnt) for mid, cnt in rows}

            results: list[RecentMindmapItem] = []
            for m in mindmaps:
                ts = m.updated_at.astimezone().strftime("%d/%m/%Y %H:%M") if m.updated_at else ""
                results.append(
                    RecentMindmapItem(
                        mindmap_id=m.id,
                        title=m.title,
                        subject_name=subject_map.get(m.subject_id or "", "Chủ đề độc lập"),
                        node_count=node_counts.get(m.id, 0),
                        status=m.status,
                        updated_at_text=ts,
                    )
                )
            return results
