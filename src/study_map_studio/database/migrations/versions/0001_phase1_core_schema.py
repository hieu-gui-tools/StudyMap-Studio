"""Phase 1 core schema: workspaces, study hierarchy, mindmaps, nodes, versions, view states.

Revision ID: 0001_phase1_core
Revises:
Create Date: 2026-12-12
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0001_phase1_core"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "workspaces",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("name", sa.String(200), nullable=False),
        sa.Column("description", sa.Text(), nullable=False, server_default=""),
        sa.Column("is_default", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )

    op.create_table(
        "subjects",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column(
            "workspace_id",
            sa.String(36),
            sa.ForeignKey("workspaces.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("name", sa.String(200), nullable=False),
        sa.Column("code", sa.String(40), nullable=False, server_default=""),
        sa.Column("description", sa.Text(), nullable=False, server_default=""),
        sa.Column("icon", sa.String(32), nullable=False, server_default="📘"),
        sa.Column("color", sa.String(24), nullable=False, server_default="#0B6E8C"),
        sa.Column("sort_order", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("is_archived", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_subjects_workspace_order", "subjects", ["workspace_id", "sort_order"])

    op.create_table(
        "courses",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column(
            "subject_id",
            sa.String(36),
            sa.ForeignKey("subjects.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("name", sa.String(200), nullable=False),
        sa.Column("description", sa.Text(), nullable=False, server_default=""),
        sa.Column("sort_order", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_courses_subject_order", "courses", ["subject_id", "sort_order"])

    op.create_table(
        "topics",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column(
            "subject_id",
            sa.String(36),
            sa.ForeignKey("subjects.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "course_id",
            sa.String(36),
            sa.ForeignKey("courses.id", ondelete="CASCADE"),
            nullable=True,
        ),
        sa.Column("name", sa.String(240), nullable=False),
        sa.Column("description", sa.Text(), nullable=False, server_default=""),
        sa.Column("sort_order", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index(
        "ix_topics_subject_course_order", "topics", ["subject_id", "course_id", "sort_order"]
    )

    op.create_table(
        "outline_sets",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column(
            "subject_id",
            sa.String(36),
            sa.ForeignKey("subjects.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "course_id",
            sa.String(36),
            sa.ForeignKey("courses.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "topic_id",
            sa.String(36),
            sa.ForeignKey("topics.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("title", sa.String(240), nullable=False),
        sa.Column("description", sa.Text(), nullable=False, server_default=""),
        sa.Column("sort_order", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_outline_sets_subject_order", "outline_sets", ["subject_id", "sort_order"])

    op.create_table(
        "questions",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column(
            "outline_set_id",
            sa.String(36),
            sa.ForeignKey("outline_sets.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("order_index", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("question_number", sa.String(32), nullable=False, server_default="Câu 01"),
        sa.Column("title", sa.String(320), nullable=False),
        sa.Column("content", sa.Text(), nullable=False, server_default=""),
        sa.Column("status", sa.String(32), nullable=False, server_default="no_mindmap"),
        sa.Column("notes", sa.Text(), nullable=False, server_default=""),
        sa.Column("is_favorite", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("last_studied_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_questions_outline_order", "questions", ["outline_set_id", "order_index"])
    op.create_index("ix_questions_status", "questions", ["status"])

    op.create_table(
        "tags",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("name", sa.String(80), nullable=False, unique=True),
        sa.Column("color", sa.String(24), nullable=False, server_default="#0B6E8C"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )

    op.create_table(
        "question_tags",
        sa.Column(
            "question_id",
            sa.String(36),
            sa.ForeignKey("questions.id", ondelete="CASCADE"),
            primary_key=True,
        ),
        sa.Column(
            "tag_id",
            sa.String(36),
            sa.ForeignKey("tags.id", ondelete="CASCADE"),
            primary_key=True,
        ),
    )

    op.create_table(
        "mindmaps",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column(
            "workspace_id",
            sa.String(36),
            sa.ForeignKey("workspaces.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "subject_id",
            sa.String(36),
            sa.ForeignKey("subjects.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "topic_id",
            sa.String(36),
            sa.ForeignKey("topics.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "question_id",
            sa.String(36),
            sa.ForeignKey("questions.id", ondelete="CASCADE"),
            nullable=True,
        ),
        sa.Column("title", sa.String(320), nullable=False),
        sa.Column("description", sa.Text(), nullable=False, server_default=""),
        sa.Column("status", sa.String(32), nullable=False, server_default="draft"),
        sa.Column("theme_id", sa.String(48), nullable=False, server_default="ocean_blue"),
        sa.Column("layout_mode", sa.String(24), nullable=False, server_default="auto"),
        sa.Column("connector_style", sa.String(24), nullable=False, server_default="bezier"),
        sa.Column("root_node_id", sa.String(36), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_mindmaps_workspace", "mindmaps", ["workspace_id"])
    op.create_index("ix_mindmaps_question", "mindmaps", ["question_id"])
    op.create_index("ix_mindmaps_topic", "mindmaps", ["topic_id"])
    op.create_index("ix_mindmaps_subject", "mindmaps", ["subject_id"])

    op.create_table(
        "mindmap_nodes",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column(
            "mindmap_id",
            sa.String(36),
            sa.ForeignKey("mindmaps.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "parent_id",
            sa.String(36),
            sa.ForeignKey("mindmap_nodes.id", ondelete="CASCADE"),
            nullable=True,
        ),
        sa.Column("title", sa.String(320), nullable=False),
        sa.Column("summary", sa.Text(), nullable=False, server_default=""),
        sa.Column("detail", sa.Text(), nullable=False, server_default=""),
        sa.Column("keywords_json", sa.Text(), nullable=False, server_default="[]"),
        sa.Column("notes", sa.Text(), nullable=False, server_default=""),
        sa.Column("sort_order", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("depth", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("node_type", sa.String(24), nullable=False, server_default="branch"),
        sa.Column("color", sa.String(24), nullable=True),
        sa.Column("icon", sa.String(32), nullable=True),
        sa.Column("manual_x", sa.Float(), nullable=True),
        sa.Column("manual_y", sa.Float(), nullable=True),
        sa.Column("is_bookmarked", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("metadata_json", sa.Text(), nullable=False, server_default="{}"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index(
        "ix_mindmap_nodes_tree", "mindmap_nodes", ["mindmap_id", "parent_id", "sort_order"]
    )
    op.create_index("ix_mindmap_nodes_depth", "mindmap_nodes", ["mindmap_id", "depth"])
    op.create_index("ix_mindmap_nodes_title", "mindmap_nodes", ["title"])

    op.create_table(
        "mindmap_versions",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column(
            "mindmap_id",
            sa.String(36),
            sa.ForeignKey("mindmaps.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("version_number", sa.Integer(), nullable=False),
        sa.Column("label", sa.String(200), nullable=False, server_default=""),
        sa.Column("snapshot_json", sa.Text(), nullable=False),
        sa.Column("node_count", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index(
        "ix_mindmap_versions_mindmap_num", "mindmap_versions", ["mindmap_id", "version_number"]
    )

    op.create_table(
        "mindmap_view_states",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column(
            "mindmap_id",
            sa.String(36),
            sa.ForeignKey("mindmaps.id", ondelete="CASCADE"),
            nullable=False,
            unique=True,
        ),
        sa.Column("expanded_node_ids_json", sa.Text(), nullable=False, server_default="[]"),
        sa.Column("selected_node_id", sa.String(36), nullable=True),
        sa.Column("zoom_level", sa.Float(), nullable=False, server_default="1.0"),
        sa.Column("pan_x", sa.Float(), nullable=False, server_default="0.0"),
        sa.Column("pan_y", sa.Float(), nullable=False, server_default="0.0"),
        sa.Column("layout_mode", sa.String(24), nullable=False, server_default="auto"),
        sa.Column("theme_id", sa.String(48), nullable=False, server_default="ocean_blue"),
        sa.Column("connector_style", sa.String(24), nullable=False, server_default="bezier"),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )

    op.create_table(
        "mindmap_sources",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column(
            "mindmap_id",
            sa.String(36),
            sa.ForeignKey("mindmaps.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "node_id",
            sa.String(36),
            sa.ForeignKey("mindmap_nodes.id", ondelete="CASCADE"),
            nullable=True,
        ),
        sa.Column("source_title", sa.String(260), nullable=False),
        sa.Column("source_type", sa.String(48), nullable=False, server_default="manual"),
        sa.Column("file_name", sa.String(260), nullable=False, server_default=""),
        sa.Column("page_ref", sa.String(64), nullable=False, server_default=""),
        sa.Column("chapter_ref", sa.String(120), nullable=False, server_default=""),
        sa.Column("excerpt", sa.Text(), nullable=False, server_default=""),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index(
        "ix_mindmap_sources_mindmap_node", "mindmap_sources", ["mindmap_id", "node_id"]
    )

    op.create_table(
        "notes",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("target_type", sa.String(40), nullable=False),
        sa.Column("target_id", sa.String(36), nullable=False),
        sa.Column("title", sa.String(240), nullable=False, server_default=""),
        sa.Column("content", sa.Text(), nullable=False, server_default=""),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_notes_target", "notes", ["target_type", "target_id"])

    op.create_table(
        "bookmarks",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("target_type", sa.String(40), nullable=False),
        sa.Column("target_id", sa.String(36), nullable=False),
        sa.Column("label", sa.String(240), nullable=False, server_default=""),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_bookmarks_target", "bookmarks", ["target_type", "target_id"])

    op.create_table(
        "settings",
        sa.Column("key", sa.String(120), primary_key=True),
        sa.Column("value_json", sa.Text(), nullable=False, server_default="null"),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )

    op.create_table(
        "audit_logs",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("action", sa.String(80), nullable=False),
        sa.Column("entity_type", sa.String(60), nullable=False),
        sa.Column("entity_id", sa.String(36), nullable=False, server_default=""),
        sa.Column("detail", sa.Text(), nullable=False, server_default=""),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_audit_logs_created", "audit_logs", ["created_at"])


def downgrade() -> None:
    for table in (
        "audit_logs",
        "settings",
        "bookmarks",
        "notes",
        "mindmap_sources",
        "mindmap_view_states",
        "mindmap_versions",
        "mindmap_nodes",
        "mindmaps",
        "question_tags",
        "tags",
        "questions",
        "outline_sets",
        "topics",
        "courses",
        "subjects",
        "workspaces",
    ):
        op.drop_table(table)
