"""quiz title

Revision ID: 0006
Revises: 0005
Create Date: 2026-12-09

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "0006"
down_revision: Union[str, Sequence[str], None] = "0005"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table("quizzes") as batch:
        batch.add_column(sa.Column("title", sa.String(200), nullable=True))
    op.execute(sa.text("UPDATE quizzes SET title = topic"))
    with op.batch_alter_table("quizzes") as batch:
        batch.alter_column("title", existing_type=sa.String(200), nullable=False)
        batch.create_check_constraint("ck_quizzes_title_not_blank", "length(trim(title)) > 0")


def downgrade() -> None:
    with op.batch_alter_table("quizzes") as batch:
        batch.drop_constraint("ck_quizzes_title_not_blank", type_="check")
        batch.drop_column("title")
