"""Question, Tag, and QuestionTag ORM models."""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import Boolean, DateTime, ForeignKey, Index, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from study_map_studio.core.constants import QuestionStatus
from study_map_studio.database.base import Base, TimestampMixin, UUIDPrimaryKeyMixin


class Question(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "questions"
    __table_args__ = (
        Index("ix_questions_outline_order", "outline_set_id", "order_index"),
        Index("ix_questions_status", "status"),
    )

    outline_set_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("outline_sets.id", ondelete="CASCADE"), nullable=False
    )
    order_index: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    question_number: Mapped[str] = mapped_column(String(32), default="Câu 01", nullable=False)
    title: Mapped[str] = mapped_column(String(320), nullable=False)
    content: Mapped[str] = mapped_column(Text, default="", nullable=False)
    status: Mapped[str] = mapped_column(
        String(32), default=QuestionStatus.NO_MINDMAP.value, nullable=False
    )
    notes: Mapped[str] = mapped_column(Text, default="", nullable=False)
    is_favorite: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    last_studied_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    outline_set = relationship("OutlineSet", back_populates="questions")
    mindmaps = relationship("Mindmap", back_populates="question", cascade="all, delete-orphan")
    question_tags = relationship(
        "QuestionTag", back_populates="question", cascade="all, delete-orphan"
    )


class Tag(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "tags"

    name: Mapped[str] = mapped_column(String(80), unique=True, nullable=False)
    color: Mapped[str] = mapped_column(String(24), default="#0B6E8C", nullable=False)

    question_tags = relationship("QuestionTag", back_populates="tag", cascade="all, delete-orphan")


class QuestionTag(Base):
    __tablename__ = "question_tags"

    question_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("questions.id", ondelete="CASCADE"), primary_key=True
    )
    tag_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("tags.id", ondelete="CASCADE"), primary_key=True
    )

    question = relationship("Question", back_populates="question_tags")
    tag = relationship("Tag", back_populates="question_tags")
