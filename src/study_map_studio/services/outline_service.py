"""OutlineSet and Question management service."""

from __future__ import annotations

import re
from dataclasses import dataclass

from sqlalchemy import func, select

from study_map_studio.core.constants import QuestionStatus
from study_map_studio.core.exceptions import NotFoundError, ValidationError
from study_map_studio.database.base import utc_now
from study_map_studio.database.database import DatabaseManager
from study_map_studio.models.mindmap import Mindmap
from study_map_studio.models.mindmap_node import MindmapNode
from study_map_studio.models.outline import OutlineSet
from study_map_studio.models.question import Question
from study_map_studio.models.subject import Subject
from study_map_studio.repositories.outline_repo import OutlineRepository
from study_map_studio.repositories.subject_repo import SubjectRepository
from study_map_studio.utils.text import normalize_vi_search, parse_bulk_questions

_Q_PREFIX_RE = re.compile(
    r"^(?:câu|cau|bài|bai|question|q)\s*\d+\s*(?:([.:\-–—)])\s*)?(.*)$",
    re.IGNORECASE,
)


def _strip_redundant_number_prefix(title: str) -> str:
    cleaned = title.strip()
    m = _Q_PREFIX_RE.match(cleaned)
    if m and m.group(2).strip():
        return m.group(2).strip()
    return cleaned


def sync_numbered_label(
    existing_text: str,
    new_number: str,
    fallback_body: str,
    *,
    force_replace_body: bool = False,
) -> str:
    """Update leading 'Câu XX.' prefix cleanly while preserving body unless replaced."""
    fallback_clean = _strip_redundant_number_prefix(fallback_body) or fallback_body.strip()
    if force_replace_body:
        return f"{new_number}. {fallback_clean}" if fallback_clean else new_number
    cleaned = existing_text.strip()
    m = _Q_PREFIX_RE.match(cleaned)
    if m:
        sep = m.group(1) or "."
        body = m.group(2).strip() or fallback_clean
        return f"{new_number}{sep} {body}" if body else new_number
    body = cleaned or fallback_clean
    return f"{new_number}. {body}" if body else new_number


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
        favorite_only: bool = False,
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
                if favorite_only and not q.is_favorite:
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

    def _sync_question_mindmaps(
        self,
        session,
        question: Question,
        *,
        force_replace_body: bool = False,
    ) -> list[str]:
        """Synchronize linked Mindmap title and Root Node title with Question number/title."""
        synced_ids: list[str] = []
        mindmaps = list(
            session.scalars(select(Mindmap).where(Mindmap.question_id == question.id))
        )
        for mm in mindmaps:
            changed = False
            new_mm_title = sync_numbered_label(
                mm.title,
                question.question_number,
                question.title,
                force_replace_body=force_replace_body,
            )
            if new_mm_title and mm.title != new_mm_title:
                mm.title = new_mm_title
                changed = True

            root_node = session.get(MindmapNode, mm.root_node_id) if mm.root_node_id else None
            if root_node is None:
                root_node = session.scalar(
                    select(MindmapNode).where(
                        MindmapNode.mindmap_id == mm.id,
                        MindmapNode.parent_id.is_(None),
                    )
                )
            if root_node is not None:
                new_root_title = sync_numbered_label(
                    root_node.title,
                    question.question_number,
                    question.title,
                    force_replace_body=force_replace_body,
                )
                if new_root_title and root_node.title != new_root_title:
                    root_node.title = new_root_title
                    changed = True

            if changed:
                mm.updated_at = utc_now()
                synced_ids.append(mm.id)
        return synced_ids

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
        sync_mindmap: bool = True,
    ) -> Question:
        with self._db.session_scope() as session:
            q = self._repo.get_question(session, question_id)
            if q is None:
                raise NotFoundError("Không tìm thấy câu hỏi.")
            num_changed = False
            title_changed = False
            if question_number is not None:
                new_num = question_number.strip() or q.question_number
                if new_num != q.question_number:
                    q.question_number = new_num
                    num_changed = True
            if title is not None:
                cleaned = _strip_redundant_number_prefix(title) or title.strip()
                if not cleaned:
                    raise ValidationError("Tiêu đề câu hỏi không được để trống.")
                if cleaned != q.title:
                    q.title = cleaned
                    title_changed = True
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
            if sync_mindmap and (num_changed or title_changed):
                self._sync_question_mindmaps(
                    session, q, force_replace_body=title_changed
                )
            session.flush()
            return q

    def delete_question(
        self,
        question_id: str,
        *,
        auto_renumber: bool = True,
        sync_mindmaps: bool = True,
    ) -> None:
        with self._db.session_scope() as session:
            q = self._repo.get_question(session, question_id)
            if q is None:
                raise NotFoundError("Không tìm thấy câu hỏi.")
            outline_set_id = q.outline_set_id
            session.delete(q)
            session.flush()
            if auto_renumber:
                questions = self._repo.list_questions(session, outline_set_id)
                for idx, rem in enumerate(questions, start=1):
                    rem.order_index = idx
                    rem.question_number = f"Câu {idx:02d}"
                    rem.title = _strip_redundant_number_prefix(rem.title)
                    if sync_mindmaps:
                        self._sync_question_mindmaps(session, rem)
                session.flush()

    def reorder_questions(
        self,
        outline_set_id: str,
        ordered_question_ids: list[str],
        *,
        auto_renumber: bool = True,
        sync_mindmaps: bool = True,
    ) -> list[str]:
        with self._db.session_scope() as session:
            existing = self._repo.list_questions(session, outline_set_id)
            by_id = {q.id: q for q in existing}
            seen: set[str] = set()
            final_list: list[Question] = []
            for qid in ordered_question_ids:
                if qid in by_id and qid not in seen:
                    seen.add(qid)
                    final_list.append(by_id[qid])
            for q in existing:
                if q.id not in seen:
                    seen.add(q.id)
                    final_list.append(q)

            synced_mm_ids: list[str] = []
            for idx, q in enumerate(final_list, start=1):
                q.order_index = idx
                if auto_renumber:
                    q.question_number = f"Câu {idx:02d}"
                    q.title = _strip_redundant_number_prefix(q.title)
                    if sync_mindmaps:
                        synced_mm_ids.extend(self._sync_question_mindmaps(session, q))
            session.flush()
            return synced_mm_ids

    def move_question_to_position(
        self,
        outline_set_id: str,
        question_id: str,
        target_position: int,
        *,
        auto_renumber: bool = True,
        sync_mindmaps: bool = True,
    ) -> list[str]:
        """Move a question to a 1-based target_position and optionally renumber + sync Mindmaps."""
        with self._db.session_scope() as session:
            questions = self._repo.list_questions(session, outline_set_id)
            ids = [q.id for q in questions]
        if question_id not in ids:
            raise NotFoundError("Không tìm thấy câu hỏi trong bộ đề cương.")
        clamped_idx = max(0, min(len(ids) - 1, int(target_position) - 1))
        ids.remove(question_id)
        ids.insert(clamped_idx, question_id)
        return self.reorder_questions(
            outline_set_id,
            ids,
            auto_renumber=auto_renumber,
            sync_mindmaps=sync_mindmaps,
        )

    def renumber_questions(
        self, outline_set_id: str, *, sync_mindmaps: bool = True
    ) -> list[str]:
        with self._db.session_scope() as session:
            questions = self._repo.list_questions(session, outline_set_id)
            synced_mm_ids: list[str] = []
            for idx, q in enumerate(questions, start=1):
                q.order_index = idx
                q.question_number = f"Câu {idx:02d}"
                q.title = _strip_redundant_number_prefix(q.title)
                if sync_mindmaps:
                    synced_mm_ids.extend(self._sync_question_mindmaps(session, q))
            session.flush()
            return synced_mm_ids
