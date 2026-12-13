"""QuizService: Generate & grade MCQ, True/False, Fill-Blank, Short Answer, Matching, Essay."""

from __future__ import annotations

import json
import random
from dataclasses import dataclass, field

from sqlalchemy import select

from study_map_studio.core.exceptions import NotFoundError, ValidationError
from study_map_studio.database.database import DatabaseManager
from study_map_studio.models.study import QuizAttempt, QuizOption, QuizQuestion, QuizSet
from study_map_studio.services.mindmap_service import MindmapService
from study_map_studio.utils.text import normalize_vi_search


@dataclass(slots=True)
class QuizQuestionDTO:
    id: str
    question_type: str
    prompt: str
    correct_answer: str
    explanation: str
    options: list[tuple[str, bool]] = field(default_factory=list)  # (label, is_correct)
    pairs: list[tuple[str, str]] = field(default_factory=list)  # for matching


@dataclass(slots=True)
class QuizSetDTO:
    id: str
    title: str
    description: str
    questions: list[QuizQuestionDTO]
    attempts_count: int
    best_score: float


@dataclass(slots=True)
class QuizGradeResult:
    score: float
    correct_count: int
    total_questions: int
    details: list[tuple[str, bool, str]]  # (prompt, is_correct, feedback)


class QuizService:
    def __init__(self, db: DatabaseManager, mindmap_service: MindmapService) -> None:
        self._db = db
        self._mm_svc = mindmap_service

    def list_quiz_sets(self, workspace_id: str) -> list[QuizSetDTO]:
        with self._db.session_scope() as session:
            sets = list(
                session.scalars(
                    select(QuizSet)
                    .where(QuizSet.workspace_id == workspace_id)
                    .order_by(QuizSet.created_at.desc())
                )
            )
            result: list[QuizSetDTO] = []
            for qs in sets:
                q_dtos = [
                    QuizQuestionDTO(
                        id=qq.id,
                        question_type=qq.question_type,
                        prompt=qq.prompt,
                        correct_answer=qq.correct_answer,
                        explanation=qq.explanation,
                        options=[(opt.label, opt.is_correct) for opt in qq.options],
                        pairs=json.loads(qq.pairs_json or "[]"),
                    )
                    for qq in qs.questions
                ]
                best = max((a.score for a in qs.attempts), default=0.0)
                result.append(
                    QuizSetDTO(
                        id=qs.id,
                        title=qs.title,
                        description=qs.description,
                        questions=q_dtos,
                        attempts_count=len(qs.attempts),
                        best_score=round(best, 1),
                    )
                )
            return result

    def generate_from_mindmaps(
        self,
        workspace_id: str,
        mindmap_ids: list[str],
        *,
        title: str,
        question_types: list[str] | None = None,
        max_questions: int = 10,
    ) -> QuizSetDTO:
        if not mindmap_ids:
            raise ValidationError("Hãy chọn ít nhất một Mindmap nguồn để tạo đề kiểm tra.")
        types = question_types or ["mcq", "true_false", "fill_blank", "short_answer"]

        pool_nodes = []
        subject_id: str | None = None
        for mid in mindmap_ids:
            agg = self._mm_svc.load_mindmap(mid)
            subject_id = subject_id or agg.subject_id
            for nd in agg.nodes.values():
                if nd.id != agg.root_node_id:
                    pool_nodes.append((agg.title, nd, agg.nodes.get(nd.parent_id or "")))

        if len(pool_nodes) < 1:
            raise ValidationError("Mindmap chưa có đủ node con để sinh câu hỏi.")

        rng = random.Random(42)
        all_summaries = [
            nd.summary.strip() or nd.title for _, nd, _ in pool_nodes if (nd.summary.strip() or nd.title)
        ]
        all_titles = [nd.title for _, nd, _ in pool_nodes]

        generated: list[QuizQuestionDTO] = []
        idx_type = 0
        for mm_title, nd, parent_nd in pool_nodes:
            if len(generated) >= max_questions:
                break
            q_type = types[idx_type % len(types)]
            idx_type += 1
            fact = nd.summary.strip() or nd.detail.strip()
            parent_title = parent_nd.title if parent_nd else mm_title

            if q_type == "mcq" and fact:
                distractors = [s for s in all_summaries if s != fact]
                rng.shuffle(distractors)
                choices = [(fact, True)] + [(d, False) for d in distractors[:3]]
                while len(choices) < 4:
                    choices.append((f"Không thuộc nhánh '{nd.title}' ({len(choices)})", False))
                rng.shuffle(choices)
                generated.append(
                    QuizQuestionDTO(
                        id="",
                        question_type="mcq",
                        prompt=f"[{mm_title}] Nội dung nào mô tả đúng về '{nd.title}'?",
                        correct_answer=fact,
                        explanation=nd.detail or fact,
                        options=choices,
                    )
                )
            elif q_type == "true_false" and fact:
                is_true = (len(generated) % 2 == 0) or len(all_summaries) < 2
                shown_fact = fact if is_true else next((s for s in all_summaries if s != fact), fact)
                ans = "Đúng" if is_true else "Sai"
                generated.append(
                    QuizQuestionDTO(
                        id="",
                        question_type="true_false",
                        prompt=f"Nhận định sau Đúng hay Sai?\n'{nd.title}': {shown_fact}",
                        correct_answer=ans,
                        explanation=f"Đáp án: {ans}. Nội dung lưu: {nd.title} — {fact}",
                        options=[("Đúng", ans == "Đúng"), ("Sai", ans == "Sai")],
                    )
                )
            elif q_type == "fill_blank":
                generated.append(
                    QuizQuestionDTO(
                        id="",
                        question_type="fill_blank",
                        prompt=f"Điền khái niệm còn thiếu thuộc nhánh '{parent_title}':\n"
                        f"[ _____ ] — {fact or 'ý quan trọng trong sơ đồ'}",
                        correct_answer=nd.title,
                        explanation=f"Khái niệm đúng: {nd.title}",
                    )
                )
            elif q_type == "matching" and len(pool_nodes) >= 3:
                sample = pool_nodes[:3]
                pairs = [
                    (item[1].title, item[1].summary.strip() or f"Thuộc {item[2].title if item[2] else mm_title}")
                    for item in sample
                ]
                generated.append(
                    QuizQuestionDTO(
                        id="",
                        question_type="matching",
                        prompt=f"[{mm_title}] Ghép đúng khái niệm với nội dung tương ứng:",
                        correct_answer="; ".join(f"{a} -> {b}" for a, b in pairs),
                        explanation="Đối chiếu theo Mindmap đã lưu.",
                        pairs=pairs,
                    )
                )
            elif q_type == "essay":
                generated.append(
                    QuizQuestionDTO(
                        id="",
                        question_type="essay",
                        prompt=f"Trình bày chi tiết về '{nd.title}' (thuộc {parent_title}):",
                        correct_answer=fact or nd.title,
                        explanation=nd.detail or fact or nd.title,
                    )
                )
            else:
                # short_answer fallback
                generated.append(
                    QuizQuestionDTO(
                        id="",
                        question_type="short_answer",
                        prompt=f"Nêu tóm tắt ý chính của '{nd.title}'?",
                        correct_answer=fact or nd.title,
                        explanation=nd.detail or fact or nd.title,
                    )
                )

        if not generated and all_titles:
            generated.append(
                QuizQuestionDTO(
                    id="",
                    question_type="short_answer",
                    prompt=f"Kể tên một thành phần của {pool_nodes[0][0]}:",
                    correct_answer=all_titles[0],
                    explanation=all_titles[0],
                )
            )

        with self._db.session_scope() as session:
            qs = QuizSet(
                workspace_id=workspace_id,
                subject_id=subject_id,
                mindmap_id=mindmap_ids[0] if len(mindmap_ids) == 1 else None,
                title=title.strip() or "Bài kiểm tra từ Mindmap",
                description=f"Sinh tự động từ {len(mindmap_ids)} Mindmap",
            )
            session.add(qs)
            session.flush()
            for idx, qdto in enumerate(generated):
                qq = QuizQuestion(
                    quiz_set_id=qs.id,
                    question_type=qdto.question_type,
                    prompt=qdto.prompt,
                    correct_answer=qdto.correct_answer,
                    explanation=qdto.explanation,
                    pairs_json=json.dumps(qdto.pairs, ensure_ascii=False),
                    sort_order=idx,
                )
                session.add(qq)
                session.flush()
                for o_idx, (lbl, is_c) in enumerate(qdto.options):
                    session.add(
                        QuizOption(
                            quiz_question_id=qq.id,
                            label=lbl,
                            is_correct=is_c,
                            sort_order=o_idx,
                        )
                    )
            session.flush()
            qs_id = qs.id

        return next(s for s in self.list_quiz_sets(workspace_id) if s.id == qs_id)

    def submit_attempt(self, quiz_set_id: str, user_answers: dict[str, str]) -> QuizGradeResult:
        with self._db.session_scope() as session:
            qs = session.get(QuizSet, quiz_set_id)
            if qs is None:
                raise NotFoundError("Không tìm thấy bộ đề kiểm tra.")

            details: list[tuple[str, bool, str]] = []
            correct_count = 0
            total = len(qs.questions)

            for qq in qs.questions:
                ans = (user_answers.get(qq.id) or "").strip()
                norm_ans = normalize_vi_search(ans)
                norm_exp = normalize_vi_search(qq.correct_answer)

                if qq.question_type in ("mcq", "true_false"):
                    ok = bool(norm_ans and norm_ans == norm_exp)
                elif qq.question_type == "matching":
                    ok = bool(norm_ans and norm_ans == norm_exp)
                else:
                    # Keyword/phrase overlap check for fill_blank, short_answer, essay
                    exp_tokens = {t for t in norm_exp.split() if len(t) >= 2}
                    ans_tokens = set(norm_ans.split())
                    overlap = len(exp_tokens & ans_tokens) / max(1, len(exp_tokens))
                    ok = bool(norm_ans and (norm_exp in norm_ans or norm_ans in norm_exp or overlap >= 0.45))

                if ok:
                    correct_count += 1
                fb = f"{'✓ Chính xác' if ok else '✗ Chưa khớp'} — Đáp án tham chiếu: {qq.correct_answer}"
                details.append((qq.prompt, ok, fb))

            score = round((correct_count / max(1, total)) * 100.0, 1)
            session.add(
                QuizAttempt(
                    quiz_set_id=quiz_set_id,
                    score=score,
                    total_questions=total,
                    correct_count=correct_count,
                    answers_json=json.dumps(user_answers, ensure_ascii=False),
                )
            )
            session.flush()
            return QuizGradeResult(
                score=score,
                correct_count=correct_count,
                total_questions=total,
                details=details,
            )

    def delete_quiz_set(self, quiz_set_id: str) -> None:
        with self._db.session_scope() as session:
            qs = session.get(QuizSet, quiz_set_id)
            if qs is not None:
                session.delete(qs)
