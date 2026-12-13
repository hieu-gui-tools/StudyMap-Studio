"""Phase 3 & 5 export_history and mindmap_templates.

Revision ID: 0003_phase3_exports_and_templates
Revises: 0002_phase2_documents
Create Date: 2026-12-12
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0003_phase3_exports_and_templates"
down_revision = "0002_phase2_documents"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "export_history",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column(
            "mindmap_id",
            sa.String(36),
            sa.ForeignKey("mindmaps.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "outline_set_id",
            sa.String(36),
            sa.ForeignKey("outline_sets.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("export_format", sa.String(24), nullable=False),
        sa.Column("scope", sa.String(40), nullable=False, server_default="all"),
        sa.Column("file_path", sa.Text(), nullable=False),
        sa.Column("file_size", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_export_history_created", "export_history", ["created_at"])

    op.create_table(
        "mindmap_templates",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("name", sa.String(200), nullable=False),
        sa.Column("category", sa.String(80), nullable=False, server_default="Tổng hợp"),
        sa.Column("description", sa.Text(), nullable=False, server_default=""),
        sa.Column("theme_id", sa.String(48), nullable=False, server_default="ocean_blue"),
        sa.Column("structure_json", sa.Text(), nullable=False),
        sa.Column("is_builtin", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )


def downgrade() -> None:
    op.drop_table("mindmap_templates")
    op.drop_table("export_history")
