"""Learning Center ORM models: Study sessions, FSRS Flashcards, Quiz & Study Planner."""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import Boolean, DateTime, Float, ForeignKey, Index, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from study_map_studio.database.base import Base, TimestampMixin, UUIDPrimaryKeyMixin, utc_now


class StudySession(UUIDPrimaryKeyMixin, Base):
    __tablename__ = "study_sessions"
    __table_args__ = (Index("ix_study_sessions_started", "started_at"),)

    workspace_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False
    )
    mindmap_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("mindmaps.id", ondelete="SET NULL"), nullable=True
    )
    question_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("questions.id", ondelete="SET NULL"), nullable=True
    )
    mode: Mapped[str] = mapped_column(String(40), default="progressive", nullable=False)
    duration_seconds: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    nodes_reviewed: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    started_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, nullable=False
    )
    ended_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class StudyProgress(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "study_progress"
    __table_args__ = (Index("ix_study_progress_mm_node", "mindmap_id", "node_id"),)

    mindmap_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("mindmaps.id", ondelete="CASCADE"), nullable=False
    )
    node_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("mindmap_nodes.id", ondelete="CASCADE"), nullable=False
    )
    rating: Mapped[str] = mapped_column(
        String(32), default="not_remembered", nullable=False
    )  # not_remembered | partial | remembered | needs_review
    review_count: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    last_reviewed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, nullable=False
    )


class ReviewSchedule(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "review_schedules"
    __table_args__ = (Index("ix_review_schedules_due", "due_date"),)

    workspace_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False
    )
    question_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("questions.id", ondelete="CASCADE"), nullable=True
    )
    mindmap_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("mindmaps.id", ondelete="CASCADE"), nullable=True
    )
    title: Mapped[str] = mapped_column(String(280), nullable=False)
    due_date: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    is_completed: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    reminder_note: Mapped[str] = mapped_column(Text, default="", nullable=False)


class Flashcard(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "flashcards"
    __table_args__ = (
        Index("ix_flashcards_workspace_due", "workspace_id", "next_due_at"),
        Index("ix_flashcards_mindmap", "mindmap_id"),
    )

    workspace_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False
    )
    subject_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("subjects.id", ondelete="SET NULL"), nullable=True
    )
    mindmap_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("mindmaps.id", ondelete="SET NULL"), nullable=True
    )
    node_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("mindmap_nodes.id", ondelete="SET NULL"), nullable=True
    )
    front: Mapped[str] = mapped_column(Text, nullable=False)
    back: Mapped[str] = mapped_column(Text, nullable=False)
    is_hard: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    fsrs_state: Mapped[str] = mapped_column(String(24), default="new", nullable=False)
    stability: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    difficulty: Mapped[float] = mapped_column(Float, default=5.0, nullable=False)
    reps: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    lapses: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    last_reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    next_due_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, nullable=False
    )


class QuizSet(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "quiz_sets"

    workspace_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False
    )
    subject_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("subjects.id", ondelete="SET NULL"), nullable=True
    )
    topic_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("topics.id", ondelete="SET NULL"), nullable=True
    )
    outline_set_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("outline_sets.id", ondelete="SET NULL"), nullable=True
    )
    mindmap_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("mindmaps.id", ondelete="SET NULL"), nullable=True
    )
    title: Mapped[str] = mapped_column(String(280), nullable=False)
    description: Mapped[str] = mapped_column(Text, default="", nullable=False)

    questions = relationship(
        "QuizQuestion",
        back_populates="quiz_set",
        cascade="all, delete-orphan",
        order_by="QuizQuestion.sort_order",
    )
    attempts = relationship(
        "QuizAttempt",
        back_populates="quiz_set",
        cascade="all, delete-orphan",
        order_by="QuizAttempt.completed_at.desc()",
    )


class QuizQuestion(UUIDPrimaryKeyMixin, Base):
    __tablename__ = "quiz_questions"

    quiz_set_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("quiz_sets.id", ondelete="CASCADE"), nullable=False
    )
    question_type: Mapped[str] = mapped_column(
        String(24), nullable=False
    )  # mcq | true_false | fill_blank | short_answer | matching | essay
    prompt: Mapped[str] = mapped_column(Text, nullable=False)
    correct_answer: Mapped[str] = mapped_column(Text, default="", nullable=False)
    explanation: Mapped[str] = mapped_column(Text, default="", nullable=False)
    pairs_json: Mapped[str] = mapped_column(Text, default="[]", nullable=False)
    sort_order: Mapped[int] = mapped_column(Integer, default=0, nullable=False)

    quiz_set = relationship("QuizSet", back_populates="questions")
    options = relationship(
        "QuizOption",
        back_populates="question",
        cascade="all, delete-orphan",
        order_by="QuizOption.sort_order",
    )


class QuizOption(UUIDPrimaryKeyMixin, Base):
    __tablename__ = "quiz_options"

    quiz_question_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("quiz_questions.id", ondelete="CASCADE"), nullable=False
    )
    label: Mapped[str] = mapped_column(Text, nullable=False)
    is_correct: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    sort_order: Mapped[int] = mapped_column(Integer, default=0, nullable=False)

    question = relationship("QuizQuestion", back_populates="options")


class QuizAttempt(UUIDPrimaryKeyMixin, Base):
    __tablename__ = "quiz_attempts"

    quiz_set_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("quiz_sets.id", ondelete="CASCADE"), nullable=False
    )
    score: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    total_questions: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    correct_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    answers_json: Mapped[str] = mapped_column(Text, default="{}", nullable=False)
    completed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, nullable=False
    )

    quiz_set = relationship("QuizSet", back_populates="attempts")


class StudyPlan(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "study_plans"

    workspace_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False
    )
    title: Mapped[str] = mapped_column(String(240), nullable=False)
    target_date: Mapped[str] = mapped_column(String(32), nullable=False)  # YYYY-MM-DD
    daily_goal_questions: Mapped[int] = mapped_column(Integer, default=5, nullable=False)
    completed_questions: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    question_ids_json: Mapped[str] = mapped_column(Text, default="[]", nullable=False)
    notes: Mapped[str] = mapped_column(Text, default="", nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
