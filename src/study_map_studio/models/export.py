"""ExportHistory and MindmapTemplate ORM models (Phase 3 & 5)."""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import Boolean, DateTime, ForeignKey, Index, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from study_map_studio.database.base import Base, TimestampMixin, UUIDPrimaryKeyMixin, utc_now


class ExportHistory(UUIDPrimaryKeyMixin, Base):
    __tablename__ = "export_history"
    __table_args__ = (Index("ix_export_history_created", "created_at"),)

    mindmap_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("mindmaps.id", ondelete="SET NULL"), nullable=True
    )
    outline_set_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("outline_sets.id", ondelete="SET NULL"), nullable=True
    )
    export_format: Mapped[str] = mapped_column(String(24), nullable=False)
    scope: Mapped[str] = mapped_column(String(40), default="all", nullable=False)
    file_path: Mapped[str] = mapped_column(Text, nullable=False)
    file_size: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, nullable=False
    )


class MindmapTemplate(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "mindmap_templates"

    name: Mapped[str] = mapped_column(String(200), nullable=False)
    category: Mapped[str] = mapped_column(String(80), default="Tổng hợp", nullable=False)
    description: Mapped[str] = mapped_column(Text, default="", nullable=False)
    theme_id: Mapped[str] = mapped_column(String(48), default="ocean_blue", nullable=False)
    structure_json: Mapped[str] = mapped_column(Text, nullable=False)
    is_builtin: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
