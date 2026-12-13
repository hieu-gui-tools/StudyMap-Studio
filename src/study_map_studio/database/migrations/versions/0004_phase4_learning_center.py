"""Phase 4 learning center tables: sessions, progress, schedules, flashcards, quizzes, plans.

Revision ID: 0004_phase4_learning_center
Revises: 0003_phase3_exports_and_templates
Create Date: 2026-12-12
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0004_phase4_learning_center"
down_revision = "0003_phase3_exports_and_templates"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "study_sessions",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column(
            "workspace_id",
            sa.String(36),
            sa.ForeignKey("workspaces.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "mindmap_id",
            sa.String(36),
            sa.ForeignKey("mindmaps.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "question_id",
            sa.String(36),
            sa.ForeignKey("questions.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("mode", sa.String(40), nullable=False, server_default="progressive"),
        sa.Column("duration_seconds", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("nodes_reviewed", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("ended_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index("ix_study_sessions_started", "study_sessions", ["started_at"])

    op.create_table(
        "study_progress",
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
            nullable=False,
        ),
        sa.Column("rating", sa.String(32), nullable=False, server_default="not_remembered"),
        sa.Column("review_count", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("last_reviewed_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_study_progress_mm_node", "study_progress", ["mindmap_id", "node_id"])

    op.create_table(
        "review_schedules",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column(
            "workspace_id",
            sa.String(36),
            sa.ForeignKey("workspaces.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "question_id",
            sa.String(36),
            sa.ForeignKey("questions.id", ondelete="CASCADE"),
            nullable=True,
        ),
        sa.Column(
            "mindmap_id",
            sa.String(36),
            sa.ForeignKey("mindmaps.id", ondelete="CASCADE"),
            nullable=True,
        ),
        sa.Column("title", sa.String(280), nullable=False),
        sa.Column("due_date", sa.DateTime(timezone=True), nullable=False),
        sa.Column("is_completed", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("reminder_note", sa.Text(), nullable=False, server_default=""),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_review_schedules_due", "review_schedules", ["due_date"])

    op.create_table(
        "flashcards",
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
            "mindmap_id",
            sa.String(36),
            sa.ForeignKey("mindmaps.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "node_id",
            sa.String(36),
            sa.ForeignKey("mindmap_nodes.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("front", sa.Text(), nullable=False),
        sa.Column("back", sa.Text(), nullable=False),
        sa.Column("is_hard", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("fsrs_state", sa.String(24), nullable=False, server_default="new"),
        sa.Column("stability", sa.Float(), nullable=False, server_default="0.0"),
        sa.Column("difficulty", sa.Float(), nullable=False, server_default="5.0"),
        sa.Column("reps", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("lapses", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("last_reviewed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("next_due_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_flashcards_workspace_due", "flashcards", ["workspace_id", "next_due_at"])
    op.create_index("ix_flashcards_mindmap", "flashcards", ["mindmap_id"])

    op.create_table(
        "quiz_sets",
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
            "mindmap_id",
            sa.String(36),
            sa.ForeignKey("mindmaps.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("title", sa.String(280), nullable=False),
        sa.Column("description", sa.Text(), nullable=False, server_default=""),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )

    op.create_table(
        "quiz_questions",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column(
            "quiz_set_id",
            sa.String(36),
            sa.ForeignKey("quiz_sets.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("question_type", sa.String(24), nullable=False),
        sa.Column("prompt", sa.Text(), nullable=False),
        sa.Column("correct_answer", sa.Text(), nullable=False, server_default=""),
        sa.Column("explanation", sa.Text(), nullable=False, server_default=""),
        sa.Column("pairs_json", sa.Text(), nullable=False, server_default="[]"),
        sa.Column("sort_order", sa.Integer(), nullable=False, server_default="0"),
    )

    op.create_table(
        "quiz_options",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column(
            "quiz_question_id",
            sa.String(36),
            sa.ForeignKey("quiz_questions.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("label", sa.Text(), nullable=False),
        sa.Column("is_correct", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("sort_order", sa.Integer(), nullable=False, server_default="0"),
    )

    op.create_table(
        "quiz_attempts",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column(
            "quiz_set_id",
            sa.String(36),
            sa.ForeignKey("quiz_sets.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("score", sa.Float(), nullable=False, server_default="0.0"),
        sa.Column("total_questions", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("correct_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("answers_json", sa.Text(), nullable=False, server_default="{}"),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=False),
    )

    op.create_table(
        "study_plans",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column(
            "workspace_id",
            sa.String(36),
            sa.ForeignKey("workspaces.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("title", sa.String(240), nullable=False),
        sa.Column("target_date", sa.String(32), nullable=False),
        sa.Column("daily_goal_questions", sa.Integer(), nullable=False, server_default="5"),
        sa.Column("completed_questions", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("question_ids_json", sa.Text(), nullable=False, server_default="[]"),
        sa.Column("notes", sa.Text(), nullable=False, server_default=""),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )


def downgrade() -> None:
    for table in (
        "study_plans",
        "quiz_attempts",
        "quiz_options",
        "quiz_questions",
        "quiz_sets",
        "flashcards",
        "review_schedules",
        "study_progress",
        "study_sessions",
    ):
        op.drop_table(table)
