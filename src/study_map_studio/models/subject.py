"""Subject ORM model."""

from __future__ import annotations

from sqlalchemy import Boolean, ForeignKey, Index, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from study_map_studio.database.base import Base, TimestampMixin, UUIDPrimaryKeyMixin


class Subject(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "subjects"
    __table_args__ = (
        Index("ix_subjects_workspace_order", "workspace_id", "sort_order"),
    )

    workspace_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False
    )
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    code: Mapped[str] = mapped_column(String(40), default="", nullable=False)
    description: Mapped[str] = mapped_column(Text, default="", nullable=False)
    icon: Mapped[str] = mapped_column(String(32), default="📘", nullable=False)
    color: Mapped[str] = mapped_column(String(24), default="#0B6E8C", nullable=False)
    sort_order: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    is_archived: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)

    workspace = relationship("Workspace", back_populates="subjects")
    courses = relationship(
        "Course",
        back_populates="subject",
        cascade="all, delete-orphan",
        order_by="Course.sort_order",
    )
    topics = relationship(
        "Topic",
        back_populates="subject",
        cascade="all, delete-orphan",
        order_by="Topic.sort_order",
    )
    outline_sets = relationship(
        "OutlineSet",
        back_populates="subject",
        cascade="all, delete-orphan",
        order_by="OutlineSet.sort_order",
    )
    mindmaps = relationship("Mindmap", back_populates="subject")
