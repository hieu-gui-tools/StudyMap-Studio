"""Outline Set ORM model."""

from __future__ import annotations

from sqlalchemy import ForeignKey, Index, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from study_map_studio.database.base import Base, TimestampMixin, UUIDPrimaryKeyMixin


class OutlineSet(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "outline_sets"
    __table_args__ = (
        Index("ix_outline_sets_subject_order", "subject_id", "sort_order"),
    )

    subject_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("subjects.id", ondelete="CASCADE"), nullable=False
    )
    course_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("courses.id", ondelete="SET NULL"), nullable=True
    )
    topic_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("topics.id", ondelete="SET NULL"), nullable=True
    )
    title: Mapped[str] = mapped_column(String(240), nullable=False)
    description: Mapped[str] = mapped_column(Text, default="", nullable=False)
    sort_order: Mapped[int] = mapped_column(Integer, default=0, nullable=False)

    subject = relationship("Subject", back_populates="outline_sets")
    course = relationship("Course", back_populates="outline_sets")
    topic = relationship("Topic", back_populates="outline_sets")
    questions = relationship(
        "Question",
        back_populates="outline_set",
        cascade="all, delete-orphan",
        order_by="Question.order_index",
    )
