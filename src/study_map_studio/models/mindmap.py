"""Mindmap, MindmapVersion, MindmapViewState, and MindmapSource ORM models."""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import DateTime, Float, ForeignKey, Index, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from study_map_studio.core.constants import MindmapStatus
from study_map_studio.database.base import Base, TimestampMixin, UUIDPrimaryKeyMixin, utc_now


class Mindmap(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "mindmaps"
    __table_args__ = (
        Index("ix_mindmaps_workspace", "workspace_id"),
        Index("ix_mindmaps_question", "question_id"),
        Index("ix_mindmaps_topic", "topic_id"),
        Index("ix_mindmaps_subject", "subject_id"),
    )

    workspace_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False
    )
    subject_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("subjects.id", ondelete="SET NULL"), nullable=True
    )
    topic_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("topics.id", ondelete="SET NULL"), nullable=True
    )
    question_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("questions.id", ondelete="CASCADE"), nullable=True
    )
    title: Mapped[str] = mapped_column(String(320), nullable=False)
    description: Mapped[str] = mapped_column(Text, default="", nullable=False)
    status: Mapped[str] = mapped_column(
        String(32), default=MindmapStatus.DRAFT.value, nullable=False
    )
    theme_id: Mapped[str] = mapped_column(String(48), default="ocean_blue", nullable=False)
    layout_mode: Mapped[str] = mapped_column(String(24), default="auto", nullable=False)
    connector_style: Mapped[str] = mapped_column(String(24), default="bezier", nullable=False)
    root_node_id: Mapped[str | None] = mapped_column(String(36), nullable=True)

    workspace = relationship("Workspace", back_populates="mindmaps")
    subject = relationship("Subject", back_populates="mindmaps")
    topic = relationship("Topic", back_populates="mindmaps")
    question = relationship("Question", back_populates="mindmaps")
    nodes = relationship(
        "MindmapNode",
        back_populates="mindmap",
        cascade="all, delete-orphan",
        order_by="MindmapNode.sort_order",
    )
    versions = relationship(
        "MindmapVersion",
        back_populates="mindmap",
        cascade="all, delete-orphan",
        order_by="MindmapVersion.version_number.desc()",
    )
    view_state = relationship(
        "MindmapViewState",
        back_populates="mindmap",
        cascade="all, delete-orphan",
        uselist=False,
    )
    sources = relationship(
        "MindmapSource",
        back_populates="mindmap",
        cascade="all, delete-orphan",
    )


class MindmapVersion(UUIDPrimaryKeyMixin, Base):
    __tablename__ = "mindmap_versions"
    __table_args__ = (
        Index("ix_mindmap_versions_mindmap_num", "mindmap_id", "version_number"),
    )

    mindmap_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("mindmaps.id", ondelete="CASCADE"), nullable=False
    )
    version_number: Mapped[int] = mapped_column(Integer, nullable=False)
    label: Mapped[str] = mapped_column(String(200), default="", nullable=False)
    snapshot_json: Mapped[str] = mapped_column(Text, nullable=False)
    node_count: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, nullable=False
    )

    mindmap = relationship("Mindmap", back_populates="versions")


class MindmapViewState(UUIDPrimaryKeyMixin, Base):
    __tablename__ = "mindmap_view_states"

    mindmap_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("mindmaps.id", ondelete="CASCADE"), unique=True, nullable=False
    )
    expanded_node_ids_json: Mapped[str] = mapped_column(Text, default="[]", nullable=False)
    selected_node_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    zoom_level: Mapped[float] = mapped_column(Float, default=1.0, nullable=False)
    pan_x: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    pan_y: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    layout_mode: Mapped[str] = mapped_column(String(24), default="auto", nullable=False)
    theme_id: Mapped[str] = mapped_column(String(48), default="ocean_blue", nullable=False)
    connector_style: Mapped[str] = mapped_column(String(24), default="bezier", nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, onupdate=utc_now, nullable=False
    )

    mindmap = relationship("Mindmap", back_populates="view_state")


class MindmapSource(UUIDPrimaryKeyMixin, Base):
    __tablename__ = "mindmap_sources"
    __table_args__ = (
        Index("ix_mindmap_sources_mindmap_node", "mindmap_id", "node_id"),
    )

    mindmap_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("mindmaps.id", ondelete="CASCADE"), nullable=False
    )
    node_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("mindmap_nodes.id", ondelete="CASCADE"), nullable=True
    )
    source_title: Mapped[str] = mapped_column(String(260), nullable=False)
    source_type: Mapped[str] = mapped_column(String(48), default="manual", nullable=False)
    file_name: Mapped[str] = mapped_column(String(260), default="", nullable=False)
    page_ref: Mapped[str] = mapped_column(String(64), default="", nullable=False)
    chapter_ref: Mapped[str] = mapped_column(String(120), default="", nullable=False)
    excerpt: Mapped[str] = mapped_column(Text, default="", nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, nullable=False
    )

    mindmap = relationship("Mindmap", back_populates="sources")
