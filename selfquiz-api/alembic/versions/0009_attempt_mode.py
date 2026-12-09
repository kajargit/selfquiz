"""attempt mode

Revision ID: 0009
Revises: 0008
Create Date: 2026-12-09

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "0009"
down_revision: Union[str, Sequence[str], None] = "0008"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table("attempts") as batch:
        batch.add_column(sa.Column("mode", sa.String(10), server_default="all", nullable=False))
        batch.create_check_constraint("ck_attempts_mode_valid", "mode IN ('all', 'wrong')")


def downgrade() -> None:
    with op.batch_alter_table("attempts") as batch:
        batch.drop_constraint("ck_attempts_mode_valid", type_="check")
        batch.drop_column("mode")
