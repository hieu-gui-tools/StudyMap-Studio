"""MindmapNode ORM model with parent_id adjacency tree."""

from __future__ import annotations

from sqlalchemy import Boolean, Float, ForeignKey, Index, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from study_map_studio.database.base import Base, TimestampMixin, UUIDPrimaryKeyMixin


class MindmapNode(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "mindmap_nodes"
    __mapper_args__ = {"confirm_deleted_rows": False}
    __table_args__ = (
        Index("ix_mindmap_nodes_tree", "mindmap_id", "parent_id", "sort_order"),
        Index("ix_mindmap_nodes_depth", "mindmap_id", "depth"),
        Index("ix_mindmap_nodes_title", "title"),
    )

    mindmap_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("mindmaps.id", ondelete="CASCADE"), nullable=False
    )
    parent_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("mindmap_nodes.id", ondelete="CASCADE"), nullable=True
    )
    title: Mapped[str] = mapped_column(String(320), nullable=False)
    summary: Mapped[str] = mapped_column(Text, default="", nullable=False)
    detail: Mapped[str] = mapped_column(Text, default="", nullable=False)
    keywords_json: Mapped[str] = mapped_column(Text, default="[]", nullable=False)
    notes: Mapped[str] = mapped_column(Text, default="", nullable=False)
    sort_order: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    depth: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    node_type: Mapped[str] = mapped_column(String(24), default="branch", nullable=False)
    color: Mapped[str | None] = mapped_column(String(24), nullable=True)
    icon: Mapped[str | None] = mapped_column(String(32), nullable=True)
    manual_x: Mapped[float | None] = mapped_column(Float, nullable=True)
    manual_y: Mapped[float | None] = mapped_column(Float, nullable=True)
    is_bookmarked: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    metadata_json: Mapped[str] = mapped_column(Text, default="{}", nullable=False)

    mindmap = relationship("Mindmap", back_populates="nodes")
