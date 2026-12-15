"""Mindmap persistence, view state, versioning, duplication, and node conversion service."""

from __future__ import annotations

import json
import re
import uuid
from dataclasses import dataclass, field
from typing import Any

from sqlalchemy import func, select

from study_map_studio.ai_prompt.schemas import (
    MindmapDocumentSchema,
    MindmapNodeSchema,
    SourceRefSchema,
)
from study_map_studio.core.constants import MindmapStatus, QuestionStatus
from study_map_studio.core.exceptions import NotFoundError, ValidationError
from study_map_studio.database.base import new_uuid, utc_now
from study_map_studio.database.database import DatabaseManager
from study_map_studio.mindmap.models import NodeData, ViewStateData
from study_map_studio.models.mindmap import (
    Mindmap,
    MindmapSource,
    MindmapVersion,
    MindmapViewState,
)
from study_map_studio.models.mindmap_node import MindmapNode
from study_map_studio.models.outline import OutlineSet
from study_map_studio.models.question import Question
from study_map_studio.models.subject import Subject
from study_map_studio.models.topic import Topic
from study_map_studio.repositories.mindmap_repo import MindmapRepository
from study_map_studio.repositories.workspace_repo import WorkspaceRepository
from study_map_studio.utils.text import normalize_vi_search

_LEADING_NUM_RE = re.compile(r"^(?:cau|bai|phan|chuong)?\s*0*(\d+)(?:\s*[:.\-)]|\s+|$)")


def _extract_leading_number(title: str) -> int | None:
    m = _LEADING_NUM_RE.match(normalize_vi_search(title))
    if not m:
        return None
    try:
        return int(m.group(1))
    except ValueError:
        return None


def _clean_word_bank(terms: list[str]) -> list[str]:
    cleaned: list[str] = []
    seen: set[str] = set()
    for raw in terms:
        s = str(raw).strip()
        k = s.casefold()
        if s and k not in seen:
            seen.add(k)
            cleaned.append(s)
    return cleaned


@dataclass(slots=True)
class SourceRefData:
    id: str
    node_id: str | None
    source_title: str
    source_type: str
    file_name: str
    page_ref: str
    chapter_ref: str
    excerpt: str


@dataclass(slots=True)
class MindmapAggregate:
    mindmap_id: str
    workspace_id: str
    subject_id: str | None
    topic_id: str | None
    question_id: str | None
    title: str
    description: str
    status: str
    root_node_id: str
    nodes: dict[str, NodeData]
    view_state: ViewStateData
    sources: list[SourceRefData]
    child_counts: dict[str, int]
    word_bank: list[str] = field(default_factory=list)
    ai_explanations: dict[str, dict[str, Any]] = field(default_factory=dict)
    subject_name: str = ""


@dataclass(slots=True)
class MindmapSummaryItem:
    id: str
    title: str
    description: str
    subject_id: str | None
    subject_name: str
    topic_id: str | None
    question_id: str | None
    status: str
    theme_id: str
    node_count: int
    updated_at_text: str
    topic_name: str = ""
    outline_set_id: str | None = None
    outline_set_title: str = ""
    is_favorite: bool = False
    order_index: int = 0


@dataclass(slots=True)
class MindmapVersionItem:
    id: str
    version_number: int
    label: str
    node_count: int
    created_at_text: str
    snapshot_json: str


class MindmapService:
    def __init__(self, db: DatabaseManager) -> None:
        self._db = db
        self._repo = MindmapRepository()
        self._ws_repo = WorkspaceRepository()

    def create_mindmap(
        self,
        workspace_id: str,
        title: str,
        *,
        subject_id: str | None = None,
        topic_id: str | None = None,
        question_id: str | None = None,
        description: str = "",
        theme_id: str = "ocean_blue",
        root_summary: str = "",
    ) -> Mindmap:
        cleaned = title.strip()
        if not cleaned:
            raise ValidationError("Tên Mindmap không được để trống.")

        with self._db.session_scope() as session:
            resolved_subject_id = subject_id
            if question_id is not None:
                q = session.get(Question, question_id)
                if q is None:
                    raise NotFoundError("Không tìm thấy câu hỏi.")
                outline = session.get(OutlineSet, q.outline_set_id)
                if outline is not None:
                    resolved_subject_id = outline.subject_id
                    if topic_id is None:
                        topic_id = outline.topic_id
                if q.status in (QuestionStatus.NO_MINDMAP.value, QuestionStatus.NOT_STARTED.value):
                    q.status = QuestionStatus.DRAFT.value

            root_id = new_uuid()
            mindmap = Mindmap(
                workspace_id=workspace_id,
                subject_id=resolved_subject_id,
                topic_id=topic_id,
                question_id=question_id,
                title=cleaned,
                description=description.strip(),
                status=MindmapStatus.DRAFT.value,
                theme_id=theme_id,
                layout_mode="auto",
                connector_style="bezier",
                root_node_id=root_id,
            )
            session.add(mindmap)
            session.flush()

            root_node = MindmapNode(
                id=root_id,
                mindmap_id=mindmap.id,
                parent_id=None,
                title=cleaned,
                summary=root_summary.strip(),
                detail="",
                keywords_json="[]",
                notes="",
                sort_order=0,
                depth=0,
                node_type="root",
            )
            session.add(root_node)

            view_state = MindmapViewState(
                mindmap_id=mindmap.id,
                expanded_node_ids_json=json.dumps([root_id]),
                selected_node_id=root_id,
                zoom_level=1.0,
                pan_x=0.0,
                pan_y=0.0,
                layout_mode="auto",
                theme_id=theme_id,
                connector_style="bezier",
            )
            session.add(view_state)
            self._ws_repo.add_audit_log(session, "create", "mindmap", mindmap.id, mindmap.title)
            session.flush()
            return mindmap

    def list_mindmaps(
        self,
        workspace_id: str,
        subject_id: str | None = None,
        topic_id: str | None = None,
        outline_set_id: str | None = None,
        starred_only: bool = False,
    ) -> list[MindmapSummaryItem]:
        with self._db.session_scope() as session:
            mindmaps = self._repo.list_mindmaps(
                session,
                workspace_id,
                subject_id=subject_id,
                topic_id=topic_id,
                outline_set_id=outline_set_id,
                starred_only=starred_only,
            )
            subj_map = {
                s.id: s.name
                for s in session.scalars(select(Subject).where(Subject.workspace_id == workspace_id))
            }
            mm_ids = [m.id for m in mindmaps]
            counts: dict[str, int] = {}
            if mm_ids:
                for mid, cnt in session.execute(
                    select(MindmapNode.mindmap_id, func.count(MindmapNode.id))
                    .where(MindmapNode.mindmap_id.in_(mm_ids))
                    .group_by(MindmapNode.mindmap_id)
                ).all():
                    counts[mid] = int(cnt)

            q_ids = [m.question_id for m in mindmaps if m.question_id]
            q_info_map: dict[str, tuple[str, int, bool]] = {}
            if q_ids:
                for qid, oid, q_ord, q_fav in session.execute(
                    select(
                        Question.id,
                        Question.outline_set_id,
                        Question.order_index,
                        Question.is_favorite,
                    ).where(Question.id.in_(q_ids))
                ).all():
                    q_info_map[qid] = (oid, int(q_ord), bool(q_fav))

            root_ids = [m.root_node_id for m in mindmaps if not m.question_id and m.root_node_id]
            root_bm_map: dict[str, bool] = {}
            if root_ids:
                for nid, is_bm in session.execute(
                    select(MindmapNode.id, MindmapNode.is_bookmarked).where(
                        MindmapNode.id.in_(root_ids)
                    )
                ).all():
                    root_bm_map[nid] = bool(is_bm)

            outline_ids = list({info[0] for info in q_info_map.values() if info[0]})
            outline_map: dict[str, tuple[str, str | None]] = {}
            if outline_ids:
                for oid, otitle, otid in session.execute(
                    select(OutlineSet.id, OutlineSet.title, OutlineSet.topic_id).where(
                        OutlineSet.id.in_(outline_ids)
                    )
                ).all():
                    outline_map[oid] = (otitle, otid)

            topic_ids = {
                m.topic_id for m in mindmaps if m.topic_id
            } | {otid for _, otid in outline_map.values() if otid}
            topic_map: dict[str, str] = {}
            if topic_ids:
                for tid, tname in session.execute(
                    select(Topic.id, Topic.name).where(Topic.id.in_(topic_ids))
                ).all():
                    topic_map[tid] = tname

            items: list[tuple[tuple[int, int, str], MindmapSummaryItem]] = []
            for idx, m in enumerate(mindmaps):
                q_info = q_info_map.get(m.question_id or "")
                oid = q_info[0] if q_info else None
                q_order = q_info[1] if q_info else 0
                is_fav = q_info[2] if q_info else root_bm_map.get(m.root_node_id or "", False)
                o_info = outline_map.get(oid) if oid else None
                eff_topic_id = m.topic_id or (o_info[1] if o_info else None)
                leading_num = _extract_leading_number(m.title)
                if q_info is not None:
                    sort_key = (0, q_order if q_order > 0 else (leading_num or 10**6), normalize_vi_search(m.title))
                elif leading_num is not None:
                    sort_key = (0, leading_num, normalize_vi_search(m.title))
                else:
                    sort_key = (1, idx, normalize_vi_search(m.title))

                items.append(
                    (
                        sort_key,
                        MindmapSummaryItem(
                            id=m.id,
                            title=m.title,
                            description=m.description,
                            subject_id=m.subject_id,
                            subject_name=subj_map.get(m.subject_id or "", "Độc lập"),
                            topic_id=eff_topic_id,
                            question_id=m.question_id,
                            status=m.status,
                            theme_id=m.theme_id,
                            node_count=counts.get(m.id, 0),
                            updated_at_text=m.updated_at.astimezone().strftime("%d/%m/%Y %H:%M")
                            if m.updated_at
                            else "",
                            topic_name=topic_map.get(eff_topic_id or "", ""),
                            outline_set_id=oid,
                            outline_set_title=o_info[0] if o_info else "",
                            is_favorite=is_fav,
                            order_index=q_order,
                        ),
                    )
                )
            items.sort(key=lambda pair: pair[0])
            return [pair[1] for pair in items]

    def toggle_mindmap_favorite(self, mindmap_id: str) -> bool:
        """Toggle starred/important flag on linked Question or root MindmapNode."""
        with self._db.session_scope() as session:
            mm = self._repo.get_mindmap(session, mindmap_id)
            if mm is None:
                raise NotFoundError("Không tìm thấy Mindmap.")
            if mm.question_id:
                q = session.get(Question, mm.question_id)
                if q is not None:
                    q.is_favorite = not bool(q.is_favorite)
                    session.flush()
                    return bool(q.is_favorite)
            if mm.root_node_id:
                root_nd = session.get(MindmapNode, mm.root_node_id)
                if root_nd is not None:
                    root_nd.is_bookmarked = not bool(root_nd.is_bookmarked)
                    session.flush()
                    return bool(root_nd.is_bookmarked)
            return False

    def apply_theme_to_all(self, workspace_id: str, theme_id: str) -> int:
        """Apply a global Mindmap theme across all mindmaps and view states in workspace."""
        cleaned_theme = theme_id.strip() or "ocean_blue"
        with self._db.session_scope() as session:
            mindmaps = list(
                session.scalars(select(Mindmap).where(Mindmap.workspace_id == workspace_id))
            )
            if not mindmaps:
                return 0
            mm_ids = [m.id for m in mindmaps]
            for m in mindmaps:
                m.theme_id = cleaned_theme
            for vs in session.scalars(
                select(MindmapViewState).where(MindmapViewState.mindmap_id.in_(mm_ids))
            ):
                vs.theme_id = cleaned_theme
            session.flush()
            return len(mindmaps)

    def load_mindmap(self, mindmap_id: str) -> MindmapAggregate:
        with self._db.session_scope() as session:
            mm = self._repo.get_mindmap(session, mindmap_id)
            if mm is None:
                raise NotFoundError("Không tìm thấy Mindmap.")
            db_nodes = self._repo.list_nodes(session, mindmap_id)
            child_counts = self._repo.count_children_map(session, mindmap_id)
            vs = self._repo.get_view_state(session, mindmap_id)
            db_sources = self._repo.list_sources(session, mindmap_id)

            nodes: dict[str, NodeData] = {}
            root_id = mm.root_node_id or ""
            word_bank: list[str] = []
            ai_explanations: dict[str, dict[str, Any]] = {}
            for n in db_nodes:
                if n.parent_id is None and not root_id:
                    root_id = n.id
                if n.id == root_id or n.parent_id is None:
                    try:
                        meta = json.loads(n.metadata_json or "{}")
                        if isinstance(meta, dict):
                            if isinstance(meta.get("word_bank"), list):
                                word_bank = _clean_word_bank([str(x) for x in meta["word_bank"]])
                            if isinstance(meta.get("ai_explanations"), dict):
                                ai_explanations = {
                                    str(k): dict(v)
                                    for k, v in meta["ai_explanations"].items()
                                    if isinstance(v, dict)
                                }
                    except Exception:
                        pass
                try:
                    kw = json.loads(n.keywords_json) if n.keywords_json else []
                    if not isinstance(kw, list):
                        kw = []
                except Exception:
                    kw = []
                nodes[n.id] = NodeData(
                    id=n.id,
                    parent_id=n.parent_id,
                    title=n.title,
                    summary=n.summary,
                    detail=n.detail,
                    keywords=[str(x) for x in kw],
                    notes=n.notes,
                    sort_order=n.sort_order,
                    depth=n.depth,
                    node_type=n.node_type,
                    color=n.color,
                    icon=n.icon,
                    manual_x=n.manual_x,
                    manual_y=n.manual_y,
                    is_bookmarked=n.is_bookmarked,
                )

            if vs is not None:
                try:
                    exp = set(json.loads(vs.expanded_node_ids_json or "[]"))
                except Exception:
                    exp = set()
                view_state = ViewStateData(
                    expanded_ids={nid for nid in exp if nid in nodes},
                    selected_node_id=vs.selected_node_id
                    if vs.selected_node_id in nodes
                    else root_id,
                    zoom_level=float(vs.zoom_level or 1.0),
                    pan_x=float(vs.pan_x or 0.0),
                    pan_y=float(vs.pan_y or 0.0),
                    layout_mode=vs.layout_mode or mm.layout_mode or "auto",
                    theme_id=vs.theme_id or mm.theme_id or "ocean_blue",
                    connector_style=vs.connector_style or mm.connector_style or "bezier",
                )
            else:
                view_state = ViewStateData(
                    expanded_ids={root_id} if root_id else set(),
                    selected_node_id=root_id or None,
                    layout_mode=mm.layout_mode or "auto",
                    theme_id=mm.theme_id or "ocean_blue",
                    connector_style=mm.connector_style or "bezier",
                )

            sources = [
                SourceRefData(
                    id=s.id,
                    node_id=s.node_id,
                    source_title=s.source_title,
                    source_type=s.source_type,
                    file_name=s.file_name,
                    page_ref=s.page_ref,
                    chapter_ref=s.chapter_ref,
                    excerpt=s.excerpt,
                )
                for s in db_sources
            ]

            subject_name = ""
            resolved_subj_id = mm.subject_id
            if not resolved_subj_id and mm.topic_id:
                topic_row = session.get(Topic, mm.topic_id)
                if topic_row is not None:
                    resolved_subj_id = topic_row.subject_id
            if not resolved_subj_id and mm.question_id:
                q_row = session.get(Question, mm.question_id)
                if q_row is not None:
                    out_row = session.get(OutlineSet, q_row.outline_set_id)
                    if out_row is not None:
                        resolved_subj_id = out_row.subject_id
            if resolved_subj_id:
                subj_row = session.get(Subject, resolved_subj_id)
                if subj_row is not None:
                    subject_name = subj_row.name

            return MindmapAggregate(
                mindmap_id=mm.id,
                workspace_id=mm.workspace_id,
                subject_id=mm.subject_id,
                topic_id=mm.topic_id,
                question_id=mm.question_id,
                title=mm.title,
                description=mm.description,
                status=mm.status,
                root_node_id=root_id,
                nodes=nodes,
                view_state=view_state,
                sources=sources,
                child_counts=child_counts,
                word_bank=word_bank,
                ai_explanations=ai_explanations,
                subject_name=subject_name,
            )

    def save_mindmap_state(
        self,
        mindmap_id: str,
        nodes: dict[str, NodeData],
        root_node_id: str,
        view_state: ViewStateData,
        *,
        title: str | None = None,
        status: str | None = None,
        word_bank: list[str] | None = None,
    ) -> None:
        """Persist full Mindmap node tree, recomputing depth/node_type, plus view state."""
        with self._db.session_scope() as session:
            mm = self._repo.get_mindmap(session, mindmap_id)
            if mm is None:
                raise NotFoundError("Không tìm thấy Mindmap để lưu.")

            if title is not None and title.strip():
                mm.title = title.strip()
            elif root_node_id in nodes:
                mm.title = nodes[root_node_id].title

            if status is not None:
                mm.status = status
            mm.root_node_id = root_node_id
            mm.theme_id = view_state.theme_id
            mm.layout_mode = view_state.layout_mode
            mm.connector_style = view_state.connector_style
            mm.updated_at = utc_now()

            # Compute deterministic depths & child presence
            children_map: dict[str | None, list[NodeData]] = {}
            for nd in nodes.values():
                children_map.setdefault(nd.parent_id, []).append(nd)

            depth_map: dict[str, int] = {}
            queue: list[tuple[str, int]] = [(root_node_id, 0)] if root_node_id in nodes else []
            while queue:
                nid, d = queue.pop(0)
                depth_map[nid] = d
                for child in children_map.get(nid, []):
                    queue.append((child.id, d + 1))

            existing_rows = {
                row.id: row for row in self._repo.list_nodes(session, mindmap_id)
            }
            # Delete removed nodes (clear FK order safe via SQLAlchemy delete)
            to_delete = [row for row_id, row in existing_rows.items() if row_id not in nodes]
            for row in to_delete:
                session.delete(row)
            if to_delete:
                session.flush()

            # Insert parents before children (BFS order)
            ordered_ids: list[str] = []
            bfs = [root_node_id] if root_node_id in nodes else []
            seen: set[str] = set()
            while bfs:
                cur = bfs.pop(0)
                if cur in seen:
                    continue
                seen.add(cur)
                ordered_ids.append(cur)
                for ch in sorted(children_map.get(cur, []), key=lambda x: x.sort_order):
                    bfs.append(ch.id)

            for nid in ordered_ids:
                nd = nodes[nid]
                d = depth_map.get(nid, nd.depth)
                has_children = bool(children_map.get(nid))
                n_type = "root" if nid == root_node_id else ("branch" if has_children else "leaf")
                kw_json = json.dumps(nd.keywords, ensure_ascii=False)
                row = existing_rows.get(nid)
                meta_json_val: str | None = None
                if nid == root_node_id and word_bank is not None:
                    try:
                        prev_meta = json.loads(row.metadata_json or "{}") if row is not None else {}
                        if not isinstance(prev_meta, dict):
                            prev_meta = {}
                    except Exception:
                        prev_meta = {}
                    prev_meta["word_bank"] = _clean_word_bank(word_bank)
                    meta_json_val = json.dumps(prev_meta, ensure_ascii=False)
                if row is None:
                    row = MindmapNode(
                        id=nd.id,
                        mindmap_id=mindmap_id,
                        parent_id=nd.parent_id,
                        title=nd.title,
                        summary=nd.summary,
                        detail=nd.detail,
                        keywords_json=kw_json,
                        notes=nd.notes,
                        sort_order=nd.sort_order,
                        depth=d,
                        node_type=n_type,
                        color=nd.color,
                        icon=nd.icon,
                        manual_x=nd.manual_x,
                        manual_y=nd.manual_y,
                        is_bookmarked=nd.is_bookmarked,
                        metadata_json=meta_json_val or "{}",
                    )
                    session.add(row)
                else:
                    row.parent_id = nd.parent_id
                    row.title = nd.title
                    row.summary = nd.summary
                    row.detail = nd.detail
                    row.keywords_json = kw_json
                    row.notes = nd.notes
                    row.sort_order = nd.sort_order
                    row.depth = d
                    row.node_type = n_type
                    row.color = nd.color
                    row.icon = nd.icon
                    row.manual_x = nd.manual_x
                    row.manual_y = nd.manual_y
                    row.is_bookmarked = nd.is_bookmarked
                    if meta_json_val is not None:
                        row.metadata_json = meta_json_val

            vs = self._repo.get_view_state(session, mindmap_id)
            exp_json = json.dumps(sorted(view_state.expanded_ids), ensure_ascii=False)
            if vs is None:
                vs = MindmapViewState(
                    mindmap_id=mindmap_id,
                    expanded_node_ids_json=exp_json,
                    selected_node_id=view_state.selected_node_id,
                    zoom_level=view_state.zoom_level,
                    pan_x=view_state.pan_x,
                    pan_y=view_state.pan_y,
                    layout_mode=view_state.layout_mode,
                    theme_id=view_state.theme_id,
                    connector_style=view_state.connector_style,
                )
                session.add(vs)
            else:
                vs.expanded_node_ids_json = exp_json
                vs.selected_node_id = view_state.selected_node_id
                vs.zoom_level = view_state.zoom_level
                vs.pan_x = view_state.pan_x
                vs.pan_y = view_state.pan_y
                vs.layout_mode = view_state.layout_mode
                vs.theme_id = view_state.theme_id
                vs.connector_style = view_state.connector_style
            session.flush()

    def add_source_ref(
        self,
        mindmap_id: str,
        node_id: str | None,
        source_title: str,
        *,
        page_ref: str = "",
        chapter_ref: str = "",
        excerpt: str = "",
    ) -> SourceRefData:
        cleaned = source_title.strip()
        if not cleaned:
            raise ValidationError("Tên nguồn tham khảo không được để trống.")
        with self._db.session_scope() as session:
            src = MindmapSource(
                mindmap_id=mindmap_id,
                node_id=node_id,
                source_title=cleaned,
                source_type="manual",
                page_ref=page_ref.strip(),
                chapter_ref=chapter_ref.strip(),
                excerpt=excerpt.strip(),
            )
            session.add(src)
            session.flush()
            return SourceRefData(
                id=src.id,
                node_id=src.node_id,
                source_title=src.source_title,
                source_type=src.source_type,
                file_name=src.file_name,
                page_ref=src.page_ref,
                chapter_ref=src.chapter_ref,
                excerpt=src.excerpt,
            )

    def delete_source_ref(self, source_id: str) -> None:
        with self._db.session_scope() as session:
            src = session.get(MindmapSource, source_id)
            if src is not None:
                session.delete(src)

    def duplicate_mindmap(self, mindmap_id: str, new_title: str | None = None) -> Mindmap:
        agg = self.load_mindmap(mindmap_id)
        id_map = {old_id: uuid.uuid4().hex for old_id in agg.nodes}
        with self._db.session_scope() as session:
            orig = self._repo.get_mindmap(session, mindmap_id)
            if orig is None:
                raise NotFoundError("Không tìm thấy Mindmap gốc.")
            copy_title = (new_title or f"{orig.title} (Bản sao)").strip()
            new_mm = Mindmap(
                workspace_id=orig.workspace_id,
                subject_id=orig.subject_id,
                topic_id=orig.topic_id,
                question_id=None,  # duplicate becomes standalone unless reassigned
                title=copy_title,
                description=orig.description,
                status=MindmapStatus.DRAFT.value,
                theme_id=orig.theme_id,
                layout_mode=orig.layout_mode,
                connector_style=orig.connector_style,
                root_node_id=id_map[agg.root_node_id],
            )
            session.add(new_mm)
            session.flush()

            # Insert in depth order
            ordered = sorted(agg.nodes.values(), key=lambda n: (n.depth, n.sort_order))
            for nd in ordered:
                session.add(
                    MindmapNode(
                        id=id_map[nd.id],
                        mindmap_id=new_mm.id,
                        parent_id=id_map[nd.parent_id] if nd.parent_id else None,
                        title=copy_title if nd.id == agg.root_node_id else nd.title,
                        summary=nd.summary,
                        detail=nd.detail,
                        keywords_json=json.dumps(nd.keywords, ensure_ascii=False),
                        notes=nd.notes,
                        sort_order=nd.sort_order,
                        depth=nd.depth,
                        node_type=nd.node_type,
                        color=nd.color,
                        icon=nd.icon,
                        manual_x=nd.manual_x,
                        manual_y=nd.manual_y,
                        is_bookmarked=nd.is_bookmarked,
                    )
                )
            exp_mapped = [id_map[nid] for nid in agg.view_state.expanded_ids if nid in id_map]
            session.add(
                MindmapViewState(
                    mindmap_id=new_mm.id,
                    expanded_node_ids_json=json.dumps(exp_mapped),
                    selected_node_id=id_map[agg.root_node_id],
                    zoom_level=agg.view_state.zoom_level,
                    pan_x=agg.view_state.pan_x,
                    pan_y=agg.view_state.pan_y,
                    layout_mode=agg.view_state.layout_mode,
                    theme_id=agg.view_state.theme_id,
                    connector_style=agg.view_state.connector_style,
                )
            )
            session.flush()
            return new_mm

    def convert_node_to_topic(self, mindmap_id: str, node_id: str) -> tuple[Topic, Mindmap]:
        """Convert a node subtree into a standalone Topic and new Mindmap."""
        agg = self.load_mindmap(mindmap_id)
        if node_id not in agg.nodes:
            raise NotFoundError("Không tìm thấy node cần chuyển.")
        if not agg.subject_id:
            raise ValidationError("Mindmap này chưa gắn vào Môn học để tạo Chủ đề mới.")

        target_node = agg.nodes[node_id]
        # Collect subtree
        subtree: dict[str, NodeData] = {}
        stack = [node_id]
        children_by_parent: dict[str | None, list[NodeData]] = {}
        for nd in agg.nodes.values():
            children_by_parent.setdefault(nd.parent_id, []).append(nd)
        while stack:
            cur = stack.pop()
            subtree[cur] = agg.nodes[cur]
            for ch in children_by_parent.get(cur, []):
                stack.append(ch.id)

        id_map = {old_id: uuid.uuid4().hex for old_id in subtree}

        with self._db.session_scope() as session:
            topic = Topic(
                subject_id=agg.subject_id,
                course_id=None,
                name=target_node.title,
                description=target_node.summary,
                sort_order=99,
            )
            session.add(topic)
            session.flush()

            new_root_id = id_map[node_id]
            new_mm = Mindmap(
                workspace_id=agg.workspace_id,
                subject_id=agg.subject_id,
                topic_id=topic.id,
                question_id=None,
                title=target_node.title,
                description=target_node.summary,
                status=MindmapStatus.DRAFT.value,
                theme_id=agg.view_state.theme_id,
                layout_mode="auto",
                connector_style=agg.view_state.connector_style,
                root_node_id=new_root_id,
            )
            session.add(new_mm)
            session.flush()

            base_depth = target_node.depth
            ordered = sorted(subtree.values(), key=lambda n: (n.depth, n.sort_order))
            for nd in ordered:
                new_depth = nd.depth - base_depth
                has_sub = any(c.id in subtree for c in children_by_parent.get(nd.id, []))
                session.add(
                    MindmapNode(
                        id=id_map[nd.id],
                        mindmap_id=new_mm.id,
                        parent_id=None if nd.id == node_id else id_map[nd.parent_id],  # type: ignore[index]
                        title=nd.title,
                        summary=nd.summary,
                        detail=nd.detail,
                        keywords_json=json.dumps(nd.keywords, ensure_ascii=False),
                        notes=nd.notes,
                        sort_order=0 if nd.id == node_id else nd.sort_order,
                        depth=new_depth,
                        node_type="root" if nd.id == node_id else ("branch" if has_sub else "leaf"),
                        color=nd.color,
                        icon=nd.icon,
                        is_bookmarked=nd.is_bookmarked,
                    )
                )

            session.add(
                MindmapViewState(
                    mindmap_id=new_mm.id,
                    expanded_node_ids_json=json.dumps([new_root_id]),
                    selected_node_id=new_root_id,
                    theme_id=agg.view_state.theme_id,
                    connector_style=agg.view_state.connector_style,
                )
            )
            session.flush()
            return topic, new_mm

    def export_schema_document(self, mindmap_id: str) -> MindmapDocumentSchema:
        agg = self.load_mindmap(mindmap_id)
        children_by_parent: dict[str | None, list[NodeData]] = {}
        for nd in agg.nodes.values():
            children_by_parent.setdefault(nd.parent_id, []).append(nd)
        for lst in children_by_parent.values():
            lst.sort(key=lambda x: x.sort_order)

        sources_by_node: dict[str, list[SourceRefSchema]] = {}
        for src in agg.sources:
            target_nid = src.node_id or agg.root_node_id
            sources_by_node.setdefault(target_nid, []).append(
                SourceRefSchema(
                    title=src.source_title,
                    page=src.page_ref or None,
                    chapter=src.chapter_ref or None,
                    excerpt=src.excerpt or None,
                )
            )

        def build_node(nid: str) -> MindmapNodeSchema:
            nd = agg.nodes[nid]
            return MindmapNodeSchema(
                id=nd.id,
                title=nd.title,
                summary=nd.summary,
                detail=nd.detail,
                keywords=list(nd.keywords),
                source_refs=sources_by_node.get(nid, []),
                notes=nd.notes,
                color=nd.color,
                icon=nd.icon,
                children=[build_node(ch.id) for ch in children_by_parent.get(nid, [])],
            )

        return MindmapDocumentSchema(
            schema_version="1.0",
            title=agg.title,
            description=agg.description,
            word_bank=list(agg.word_bank),
            ai_explanations={k: dict(v) for k, v in agg.ai_explanations.items()},
            root=build_node(agg.root_node_id),
        )

    def _load_root_metadata(
        self, session, mindmap_id: str, error_msg: str
    ) -> tuple[Mindmap, MindmapNode | None, dict[str, Any]]:
        mm = self._repo.get_mindmap(session, mindmap_id)
        if mm is None:
            raise NotFoundError(error_msg)
        root_node = session.get(MindmapNode, mm.root_node_id) if mm.root_node_id else None
        if root_node is None:
            db_nodes = self._repo.list_nodes(session, mindmap_id)
            root_node = next((n for n in db_nodes if n.parent_id is None), None)
        meta: dict[str, Any] = {}
        if root_node is not None:
            try:
                parsed = json.loads(root_node.metadata_json or "{}")
                if isinstance(parsed, dict):
                    meta = parsed
            except Exception:
                meta = {}
        return mm, root_node, meta

    def save_mindmap_word_bank(self, mindmap_id: str, terms: list[str]) -> list[str]:
        """Persist custom/AI Cloze Word Bank terms on the Mindmap root node's metadata_json."""
        cleaned = _clean_word_bank(terms)
        with self._db.session_scope() as session:
            mm, root_node, meta = self._load_root_metadata(
                session, mindmap_id, "Không tìm thấy Mindmap để lưu Ngân hàng từ."
            )
            if root_node is not None:
                meta["word_bank"] = cleaned
                root_node.metadata_json = json.dumps(meta, ensure_ascii=False)
                mm.updated_at = utc_now()
                session.flush()
        return cleaned

    def save_mindmap_explanation(
        self,
        mindmap_id: str,
        key: str,
        mode: str,
        focus_node_id: str,
        focus_title: str,
        content_md: str,
        source: str = "ai",
    ) -> dict[str, dict[str, Any]]:
        """Persist a Professor/Expert deep explanation on the Mindmap root node's metadata_json."""
        cleaned_key = key.strip() or f"{mode}:{focus_node_id or 'all'}"
        with self._db.session_scope() as session:
            mm, root_node, meta = self._load_root_metadata(
                session, mindmap_id, "Không tìm thấy Mindmap để lưu bài giảng Giáo sư."
            )
            explanations = meta.get("ai_explanations")
            if not isinstance(explanations, dict):
                explanations = {}
            explanations[cleaned_key] = {
                "mode": mode,
                "focus_node_id": focus_node_id,
                "focus_title": focus_title,
                "content_md": content_md,
                "source": source,
                "updated_at": utc_now().astimezone().strftime("%d/%m/%Y %H:%M:%S"),
            }
            if root_node is not None:
                meta["ai_explanations"] = explanations
                root_node.metadata_json = json.dumps(meta, ensure_ascii=False)
                mm.updated_at = utc_now()
                session.flush()
            return {str(k): dict(v) for k, v in explanations.items() if isinstance(v, dict)}

    def delete_mindmap_explanation(self, mindmap_id: str, key: str) -> dict[str, dict[str, Any]]:
        """Delete a saved Professor/Expert explanation from the Mindmap root node's metadata_json."""
        with self._db.session_scope() as session:
            mm, root_node, meta = self._load_root_metadata(
                session, mindmap_id, "Không tìm thấy Mindmap để xóa bài giảng."
            )
            explanations = meta.get("ai_explanations")
            if not isinstance(explanations, dict):
                explanations = {}
            explanations.pop(key, None)
            if root_node is not None:
                meta["ai_explanations"] = explanations
                root_node.metadata_json = json.dumps(meta, ensure_ascii=False)
                mm.updated_at = utc_now()
                session.flush()
            return {str(k): dict(v) for k, v in explanations.items() if isinstance(v, dict)}

    def create_version_snapshot(self, mindmap_id: str, label: str = "") -> MindmapVersionItem:
        doc = self.export_schema_document(mindmap_id)
        node_count, _ = doc.count_nodes_and_depth()
        snapshot_json = doc.model_dump_json(indent=2)
        with self._db.session_scope() as session:
            ver_num = self._repo.next_version_number(session, mindmap_id)
            ver = MindmapVersion(
                mindmap_id=mindmap_id,
                version_number=ver_num,
                label=label.strip() or f"Phiên bản {ver_num}",
                snapshot_json=snapshot_json,
                node_count=node_count,
            )
            session.add(ver)
            session.flush()
            return MindmapVersionItem(
                id=ver.id,
                version_number=ver.version_number,
                label=ver.label,
                node_count=ver.node_count,
                created_at_text=ver.created_at.astimezone().strftime("%d/%m/%Y %H:%M:%S"),
                snapshot_json=ver.snapshot_json,
            )

    def list_versions(self, mindmap_id: str) -> list[MindmapVersionItem]:
        with self._db.session_scope() as session:
            return [
                MindmapVersionItem(
                    id=v.id,
                    version_number=v.version_number,
                    label=v.label,
                    node_count=v.node_count,
                    created_at_text=v.created_at.astimezone().strftime("%d/%m/%Y %H:%M:%S"),
                    snapshot_json=v.snapshot_json,
                )
                for v in self._repo.list_versions(session, mindmap_id)
            ]

    def restore_version(self, mindmap_id: str, version_id: str) -> None:
        # Take safety snapshot before restoring
        self.create_version_snapshot(mindmap_id, label="Tự động lưu trước khi khôi phục")
        with self._db.session_scope() as session:
            ver = session.get(MindmapVersion, version_id)
            if ver is None or ver.mindmap_id != mindmap_id:
                raise NotFoundError("Không tìm thấy phiên bản Mindmap.")
            doc = MindmapDocumentSchema.model_validate_json(ver.snapshot_json)

        nodes: dict[str, NodeData] = {}

        def flatten(schema_node: MindmapNodeSchema, parent_id: str | None, depth: int, order: int) -> None:
            has_children = bool(schema_node.children)
            n_type = "root" if parent_id is None else ("branch" if has_children else "leaf")
            nodes[schema_node.id] = NodeData(
                id=schema_node.id,
                parent_id=parent_id,
                title=schema_node.title,
                summary=schema_node.summary,
                detail=schema_node.detail,
                keywords=list(schema_node.keywords),
                notes=schema_node.notes,
                sort_order=order,
                depth=depth,
                node_type=n_type,
                color=schema_node.color,
                icon=schema_node.icon,
            )
            for idx, ch in enumerate(schema_node.children):
                flatten(ch, schema_node.id, depth + 1, idx)

        flatten(doc.root, None, 0, 0)
        view_state = ViewStateData(
            expanded_ids={doc.root.id},
            selected_node_id=doc.root.id,
        )
        self.save_mindmap_state(mindmap_id, nodes, doc.root.id, view_state, title=doc.title)

    def delete_mindmap(self, mindmap_id: str) -> None:
        with self._db.session_scope() as session:
            mm = self._repo.get_mindmap(session, mindmap_id)
            if mm is None:
                raise NotFoundError("Không tìm thấy Mindmap.")
            question_id = mm.question_id
            self._ws_repo.add_audit_log(session, "delete", "mindmap", mm.id, mm.title)
            session.delete(mm)
            session.flush()
            if question_id:
                remaining = self._repo.get_by_question_id(session, question_id)
                if remaining is None:
                    q = session.get(Question, question_id)
                    if q is not None:
                        q.status = QuestionStatus.NO_MINDMAP.value
                        session.flush()
