"""material pages

Revision ID: 0012
Revises: 0011
Create Date: 2026-12-10

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "0012"
down_revision: Union[str, Sequence[str], None] = "0011"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table("materials") as batch:
        batch.add_column(sa.Column("page_count", sa.Integer(), nullable=True))
        batch.create_check_constraint("ck_materials_page_count_positive", "page_count IS NULL OR page_count > 0")


def downgrade() -> None:
    with op.batch_alter_table("materials") as batch:
        batch.drop_constraint("ck_materials_page_count_positive", type_="check")
        batch.drop_column("page_count")
