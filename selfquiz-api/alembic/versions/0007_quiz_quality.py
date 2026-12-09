"""quiz difficulty, instructions and option explanations

Revision ID: 0007
Revises: 0006
Create Date: 2026-12-09

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "0007"
down_revision: Union[str, Sequence[str], None] = "0006"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def remove_all_quizzes() -> None:
    for table in ("quiz_tags", "questions", "quizzes"):
        op.execute(sa.text(f"DELETE FROM {table}"))


def upgrade() -> None:
    remove_all_quizzes()
    with op.batch_alter_table("quizzes") as batch:
        batch.add_column(sa.Column("difficulty", sa.String(20), nullable=False))
        batch.add_column(sa.Column("instructions", sa.String(500), nullable=True))
        batch.create_check_constraint(
            "ck_quizzes_difficulty_valid", "difficulty IN ('beginner', 'intermediate', 'expert')"
        )
    with op.batch_alter_table("questions") as batch:
        batch.drop_column("explanation")
        batch.add_column(sa.Column("explanations", sa.JSON(), nullable=False))


def downgrade() -> None:
    remove_all_quizzes()
    with op.batch_alter_table("questions") as batch:
        batch.drop_column("explanations")
        batch.add_column(sa.Column("explanation", sa.Text(), nullable=False))
    with op.batch_alter_table("quizzes") as batch:
        batch.drop_constraint("ck_quizzes_difficulty_valid", type_="check")
        batch.drop_column("instructions")
        batch.drop_column("difficulty")
