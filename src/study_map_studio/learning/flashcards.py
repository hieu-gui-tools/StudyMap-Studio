"""FlashcardService: Auto-generation from Mindmaps, CRUD, Mark Hard & FSRS Review Queue."""

from __future__ import annotations

from dataclasses import dataclass

from sqlalchemy import select

from study_map_studio.core.exceptions import NotFoundError, ValidationError
from study_map_studio.database.base import utc_now
from study_map_studio.database.database import DatabaseManager
from study_map_studio.learning.spaced_repetition import FSRSScheduler
from study_map_studio.models.mindmap import Mindmap
from study_map_studio.models.study import Flashcard
from study_map_studio.services.mindmap_service import MindmapService


@dataclass(slots=True)
class FlashcardItem:
    id: str
    workspace_id: str
    subject_id: str | None
    mindmap_id: str | None
    mindmap_title: str
    node_id: str | None
    front: str
    back: str
    is_hard: bool
    fsrs_state: str
    stability: float
    difficulty: float
    reps: int
    lapses: int
    next_due_text: str
    is_due: bool


class FlashcardService:
    def __init__(self, db: DatabaseManager, mindmap_service: MindmapService) -> None:
        self._db = db
        self._mm_svc = mindmap_service

    def list_flashcards(
        self,
        workspace_id: str,
        *,
        mindmap_id: str | None = None,
        due_only: bool = False,
        hard_only: bool = False,
    ) -> list[FlashcardItem]:
        now = utc_now()
        with self._db.session_scope() as session:
            stmt = select(Flashcard).where(Flashcard.workspace_id == workspace_id)
            if mindmap_id:
                stmt = stmt.where(Flashcard.mindmap_id == mindmap_id)
            if hard_only:
                stmt = stmt.where(Flashcard.is_hard.is_(True))
            stmt = stmt.order_by(Flashcard.next_due_at)
            cards = list(session.scalars(stmt))

            mm_map = {
                m.id: m.title
                for m in session.scalars(select(Mindmap).where(Mindmap.workspace_id == workspace_id))
            }
            items: list[FlashcardItem] = []
            for c in cards:
                due_dt = c.next_due_at
                is_due = due_dt <= now if due_dt.tzinfo else due_dt.replace(tzinfo=now.tzinfo) <= now
                if due_only and not is_due:
                    continue
                items.append(
                    FlashcardItem(
                        id=c.id,
                        workspace_id=c.workspace_id,
                        subject_id=c.subject_id,
                        mindmap_id=c.mindmap_id,
                        mindmap_title=mm_map.get(c.mindmap_id or "", "Thẻ thủ công"),
                        node_id=c.node_id,
                        front=c.front,
                        back=c.back,
                        is_hard=c.is_hard,
                        fsrs_state=c.fsrs_state,
                        stability=c.stability,
                        difficulty=c.difficulty,
                        reps=c.reps,
                        lapses=c.lapses,
                        next_due_text=due_dt.astimezone().strftime("%d/%m %H:%M"),
                        is_due=is_due,
                    )
                )
            return items

    def create_flashcard(
        self,
        workspace_id: str,
        front: str,
        back: str,
        *,
        subject_id: str | None = None,
        mindmap_id: str | None = None,
        node_id: str | None = None,
    ) -> Flashcard:
        f_txt = front.strip()
        b_txt = back.strip()
        if not f_txt or not b_txt:
            raise ValidationError("Mặt trước và mặt sau của Flashcard không được để trống.")
        with self._db.session_scope() as session:
            card = Flashcard(
                workspace_id=workspace_id,
                subject_id=subject_id,
                mindmap_id=mindmap_id,
                node_id=node_id,
                front=f_txt,
                back=b_txt,
                next_due_at=utc_now(),
            )
            session.add(card)
            session.flush()
            return card

    def update_flashcard(self, card_id: str, front: str, back: str, is_hard: bool | None = None) -> None:
        with self._db.session_scope() as session:
            card = session.get(Flashcard, card_id)
            if card is None:
                raise NotFoundError("Không tìm thấy Flashcard.")
            if not front.strip() or not back.strip():
                raise ValidationError("Nội dung Flashcard không được để trống.")
            card.front = front.strip()
            card.back = back.strip()
            if is_hard is not None:
                card.is_hard = is_hard
            session.flush()

    def toggle_hard(self, card_id: str) -> bool:
        with self._db.session_scope() as session:
            card = session.get(Flashcard, card_id)
            if card is None:
                raise NotFoundError("Không tìm thấy Flashcard.")
            card.is_hard = not card.is_hard
            session.flush()
            return card.is_hard

    def delete_flashcard(self, card_id: str) -> None:
        with self._db.session_scope() as session:
            card = session.get(Flashcard, card_id)
            if card is not None:
                session.delete(card)

    def generate_from_mindmap(self, workspace_id: str, mindmap_id: str) -> int:
        """Auto-generate non-duplicate flashcards from a Mindmap's parent->child and detail nodes."""
        agg = self._mm_svc.load_mindmap(mindmap_id)
        children_map: dict[str | None, list] = {}
        for nd in agg.nodes.values():
            children_map.setdefault(nd.parent_id, []).append(nd)
        for lst in children_map.values():
            lst.sort(key=lambda x: x.sort_order)

        existing = self.list_flashcards(workspace_id, mindmap_id=mindmap_id)
        existing_fronts = {c.front.strip().lower() for c in existing}

        created_count = 0
        with self._db.session_scope() as session:
            for nid, nd in agg.nodes.items():
                ch_list = children_map.get(nid, [])
                if ch_list:
                    front = f"Trình bày các ý chính của: {nd.title}?"
                    back = "\n".join(
                        f"- {ch.title}" + (f": {ch.summary}" if ch.summary.strip() else "")
                        for ch in ch_list
                    )
                    if front.lower() not in existing_fronts:
                        session.add(
                            Flashcard(
                                workspace_id=workspace_id,
                                subject_id=agg.subject_id,
                                mindmap_id=mindmap_id,
                                node_id=nid,
                                front=front,
                                back=back,
                                next_due_at=utc_now(),
                            )
                        )
                        existing_fronts.add(front.lower())
                        created_count += 1

                if nd.detail.strip() or nd.summary.strip():
                    front_det = f"Giải thích nội dung / cơ chế: {nd.title}?"
                    parts = [p for p in (nd.summary.strip(), nd.detail.strip()) if p]
                    back_det = "\n".join(parts)
                    if front_det.lower() not in existing_fronts and back_det:
                        session.add(
                            Flashcard(
                                workspace_id=workspace_id,
                                subject_id=agg.subject_id,
                                mindmap_id=mindmap_id,
                                node_id=nid,
                                front=front_det,
                                back=back_det,
                                next_due_at=utc_now(),
                            )
                        )
                        existing_fronts.add(front_det.lower())
                        created_count += 1
            session.flush()
        return created_count

    def review_flashcard(self, card_id: str, rating: int) -> FlashcardItem:
        with self._db.session_scope() as session:
            card = session.get(Flashcard, card_id)
            if card is None:
                raise NotFoundError("Không tìm thấy Flashcard.")
            now = utc_now()
            nxt = FSRSScheduler.schedule(
                rating=rating,
                fsrs_state=card.fsrs_state,
                stability=card.stability,
                difficulty=card.difficulty,
                reps=card.reps,
                lapses=card.lapses,
                now=now,
            )
            card.fsrs_state = nxt.fsrs_state
            card.stability = nxt.stability
            card.difficulty = nxt.difficulty
            card.reps = nxt.reps
            card.lapses = nxt.lapses
            card.last_reviewed_at = now
            card.next_due_at = nxt.next_due_at
            if rating == 1:
                card.is_hard = True
            session.flush()

            mm = session.get(Mindmap, card.mindmap_id) if card.mindmap_id else None
            return FlashcardItem(
                id=card.id,
                workspace_id=card.workspace_id,
                subject_id=card.subject_id,
                mindmap_id=card.mindmap_id,
                mindmap_title=mm.title if mm else "Thẻ thủ công",
                node_id=card.node_id,
                front=card.front,
                back=card.back,
                is_hard=card.is_hard,
                fsrs_state=card.fsrs_state,
                stability=card.stability,
                difficulty=card.difficulty,
                reps=card.reps,
                lapses=card.lapses,
                next_due_text=card.next_due_at.astimezone().strftime("%d/%m %H:%M"),
                is_due=False,
            )
