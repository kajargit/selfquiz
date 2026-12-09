"""quizzes and tags belong to a user

Revision ID: 0004
Revises: 0003
Create Date: 2026-12-09

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "0004"
down_revision: Union[str, Sequence[str], None] = "0003"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

OWNED_TABLES = ("quizzes", "tags")


def remove_all_quizzes_and_tags() -> None:
    for table in ("quiz_tags", "tags", "questions", "quizzes"):
        op.execute(sa.text(f"DELETE FROM {table}"))


def upgrade() -> None:
    remove_all_quizzes_and_tags()
    for table in OWNED_TABLES:
        with op.batch_alter_table(table) as batch:
            batch.add_column(sa.Column("user_id", sa.Integer(), nullable=False))
            batch.create_foreign_key(f"fk_{table}_user_id_users", "users", ["user_id"], ["id"], ondelete="CASCADE")
            batch.create_index(f"ix_{table}_user_id", ["user_id"])
    with op.batch_alter_table("tags") as batch:
        batch.drop_constraint("uq_tags_key", type_="unique")
        batch.create_unique_constraint("uq_tags_user_id_key", ["user_id", "key"])


def downgrade() -> None:
    remove_all_quizzes_and_tags()
    with op.batch_alter_table("tags") as batch:
        batch.drop_constraint("uq_tags_user_id_key", type_="unique")
        batch.create_unique_constraint("uq_tags_key", ["key"])
    for table in OWNED_TABLES:
        with op.batch_alter_table(table) as batch:
            batch.drop_index(f"ix_{table}_user_id")
            batch.drop_constraint(f"fk_{table}_user_id_users", type_="foreignkey")
            batch.drop_column("user_id")
