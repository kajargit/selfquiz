"""quiz material

Revision ID: 0011
Revises: 0010
Create Date: 2026-12-10

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "0011"
down_revision: Union[str, Sequence[str], None] = "0010"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table("quizzes") as batch:
        batch.add_column(sa.Column("material_id", sa.Integer(), nullable=True))
        batch.create_foreign_key(
            "fk_quizzes_material_id_materials", "materials", ["material_id"], ["id"], ondelete="SET NULL"
        )
        batch.create_index("ix_quizzes_material_id", ["material_id"])
        batch.alter_column("topic", existing_type=sa.String(200), nullable=True)
        batch.drop_constraint("ck_quizzes_topic_not_blank", type_="check")
        batch.create_check_constraint("ck_quizzes_topic_not_blank", "topic IS NULL OR length(trim(topic)) > 0")


def downgrade() -> None:
    op.execute("DELETE FROM quizzes WHERE topic IS NULL")
    with op.batch_alter_table("quizzes") as batch:
        batch.drop_constraint("ck_quizzes_topic_not_blank", type_="check")
        batch.create_check_constraint("ck_quizzes_topic_not_blank", "length(trim(topic)) > 0")
        batch.alter_column("topic", existing_type=sa.String(200), nullable=False)
        batch.drop_index("ix_quizzes_material_id")
        batch.drop_constraint("fk_quizzes_material_id_materials", type_="foreignkey")
        batch.drop_column("material_id")
