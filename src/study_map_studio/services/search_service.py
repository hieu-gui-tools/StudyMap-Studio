"""Global Vietnamese diacritic-insensitive search service."""

from __future__ import annotations

from dataclasses import dataclass

from study_map_studio.database.database import DatabaseManager
from study_map_studio.repositories.search_repo import SearchRepository
from study_map_studio.utils.text import normalize_vi_search


@dataclass(slots=True)
class SearchHit:
    category: str
    entity_type: str
    entity_id: str
    parent_id: str | None
    title: str
    subtitle: str


class SearchService:
    def __init__(self, db: DatabaseManager) -> None:
        self._db = db
        self._repo = SearchRepository()

    def search(self, workspace_id: str, query: str, limit_per_group: int = 8) -> list[SearchHit]:
        norm_q = normalize_vi_search(query)
        if not norm_q:
            return []

        with self._db.session_scope() as session:
            data = self._repo.fetch_workspace_entities(session, workspace_id)
            hits: list[SearchHit] = []

            subj_map = {s.id: s for s in data["subjects"]}
            outline_map = {o.id: o for o in data["outlines"]}
            mm_map = {m.id: m for m in data["mindmaps"]}

            for s in data["subjects"]:
                if norm_q in normalize_vi_search(f"{s.name} {s.code} {s.description}"):
                    hits.append(
                        SearchHit(
                            category="Môn học",
                            entity_type="subject",
                            entity_id=s.id,
                            parent_id=None,
                            title=f"{s.icon} {s.name}",
                            subtitle=s.code or "Môn học",
                        )
                    )

            for c in data["courses"]:
                if norm_q in normalize_vi_search(f"{c.name} {c.description}"):
                    subj = subj_map.get(c.subject_id)
                    hits.append(
                        SearchHit(
                            category="Học phần",
                            entity_type="course",
                            entity_id=c.id,
                            parent_id=c.subject_id,
                            title=c.name,
                            subtitle=subj.name if subj else "",
                        )
                    )

            for t in data["topics"]:
                if norm_q in normalize_vi_search(f"{t.name} {t.description}"):
                    subj = subj_map.get(t.subject_id)
                    hits.append(
                        SearchHit(
                            category="Chủ đề",
                            entity_type="topic",
                            entity_id=t.id,
                            parent_id=t.subject_id,
                            title=t.name,
                            subtitle=subj.name if subj else "",
                        )
                    )

            for o in data["outlines"]:
                if norm_q in normalize_vi_search(f"{o.title} {o.description}"):
                    subj = subj_map.get(o.subject_id)
                    hits.append(
                        SearchHit(
                            category="Bộ đề cương",
                            entity_type="outline",
                            entity_id=o.id,
                            parent_id=o.subject_id,
                            title=o.title,
                            subtitle=subj.name if subj else "",
                        )
                    )

            q_count = 0
            for q in data["questions"]:
                if norm_q in normalize_vi_search(
                    f"{q.question_number} {q.title} {q.content} {q.notes}"
                ):
                    outline = outline_map.get(q.outline_set_id)
                    hits.append(
                        SearchHit(
                            category="Câu hỏi",
                            entity_type="question",
                            entity_id=q.id,
                            parent_id=q.outline_set_id,
                            title=f"{q.question_number}: {q.title}",
                            subtitle=outline.title if outline else "",
                        )
                    )
                    q_count += 1
                    if q_count >= limit_per_group:
                        break

            m_count = 0
            for m in data["mindmaps"]:
                if norm_q in normalize_vi_search(f"{m.title} {m.description}"):
                    subj = subj_map.get(m.subject_id or "")
                    hits.append(
                        SearchHit(
                            category="Mindmap",
                            entity_type="mindmap",
                            entity_id=m.id,
                            parent_id=m.subject_id,
                            title=m.title,
                            subtitle=subj.name if subj else "Mindmap độc lập",
                        )
                    )
                    m_count += 1
                    if m_count >= limit_per_group:
                        break

            n_count = 0
            for n in data["nodes"]:
                if norm_q in normalize_vi_search(
                    f"{n.title} {n.summary} {n.detail} {n.notes} {n.keywords_json}"
                ):
                    mm = mm_map.get(n.mindmap_id)
                    hits.append(
                        SearchHit(
                            category="Nút Mindmap",
                            entity_type="mindmap_node",
                            entity_id=n.id,
                            parent_id=n.mindmap_id,
                            title=n.title,
                            subtitle=f"Trong Mindmap: {mm.title}" if mm else "",
                        )
                    )
                    n_count += 1
                    if n_count >= limit_per_group:
                        break

            d_count = 0
            for d in data.get("documents", []):
                if norm_q in normalize_vi_search(f"{d.file_name} {d.title}"):
                    hits.append(
                        SearchHit(
                            category="Tài liệu",
                            entity_type="document",
                            entity_id=d.id,
                            parent_id=d.subject_id,
                            title=d.file_name,
                            subtitle=f"{d.file_type.upper()} • {d.page_count} trang",
                        )
                    )
                    d_count += 1
                    if d_count >= limit_per_group:
                        break

            f_count = 0
            for fc in data.get("flashcards", []):
                if norm_q in normalize_vi_search(f"{fc.front} {fc.back}"):
                    hits.append(
                        SearchHit(
                            category="Flashcard",
                            entity_type="flashcard",
                            entity_id=fc.id,
                            parent_id=fc.mindmap_id,
                            title=fc.front[:100],
                            subtitle=fc.back[:90],
                        )
                    )
                    f_count += 1
                    if f_count >= limit_per_group:
                        break

            return hits
