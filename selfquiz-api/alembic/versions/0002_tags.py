"""tags

Revision ID: 0002
Revises: 0001
Create Date: 2026-12-08

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "0002"
down_revision: Union[str, Sequence[str], None] = "0001"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "tags",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("name", sa.String(50), nullable=False),
        sa.Column("key", sa.String(50), nullable=False),
        sa.PrimaryKeyConstraint("id", name="pk_tags"),
        sa.UniqueConstraint("key", name="uq_tags_key"),
        sa.CheckConstraint("length(trim(name)) > 0", name="ck_tags_name_not_blank"),
    )

    op.create_table(
        "quiz_tags",
        sa.Column("quiz_id", sa.Integer(), nullable=False),
        sa.Column("tag_id", sa.Integer(), nullable=False),
        sa.PrimaryKeyConstraint("quiz_id", "tag_id", name="pk_quiz_tags"),
        sa.ForeignKeyConstraint(
            ["quiz_id"], ["quizzes.id"], ondelete="CASCADE", name="fk_quiz_tags_quiz_id_quizzes"
        ),
        sa.ForeignKeyConstraint(["tag_id"], ["tags.id"], ondelete="CASCADE", name="fk_quiz_tags_tag_id_tags"),
    )


def downgrade() -> None:
    op.drop_table("quiz_tags")
    op.drop_table("tags")
