"""Add topic_id and outline_set_id scope columns to quiz_sets.

Revision ID: 0005_quiz_set_scope_columns
Revises: 0004_phase4_learning_center
Create Date: 2026-12-13
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0005_quiz_set_scope_columns"
down_revision = "0004_phase4_learning_center"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("quiz_sets") as batch_op:
        batch_op.add_column(sa.Column("topic_id", sa.String(36), nullable=True))
        batch_op.add_column(sa.Column("outline_set_id", sa.String(36), nullable=True))
        batch_op.create_foreign_key(
            "fk_quiz_sets_topic_id",
            "topics",
            ["topic_id"],
            ["id"],
            ondelete="SET NULL",
        )
        batch_op.create_foreign_key(
            "fk_quiz_sets_outline_set_id",
            "outline_sets",
            ["outline_set_id"],
            ["id"],
            ondelete="SET NULL",
        )
        batch_op.create_index("ix_quiz_sets_subject", ["subject_id"])
        batch_op.create_index("ix_quiz_sets_topic", ["topic_id"])
        batch_op.create_index("ix_quiz_sets_outline", ["outline_set_id"])


def downgrade() -> None:
    with op.batch_alter_table("quiz_sets") as batch_op:
        batch_op.drop_index("ix_quiz_sets_outline")
        batch_op.drop_index("ix_quiz_sets_topic")
        batch_op.drop_index("ix_quiz_sets_subject")
        batch_op.drop_constraint("fk_quiz_sets_outline_set_id", type_="foreignkey")
        batch_op.drop_constraint("fk_quiz_sets_topic_id", type_="foreignkey")
        batch_op.drop_column("outline_set_id")
        batch_op.drop_column("topic_id")
