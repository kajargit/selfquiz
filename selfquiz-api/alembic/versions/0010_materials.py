"""materials

Revision ID: 0010
Revises: 0009
Create Date: 2026-12-10

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "0010"
down_revision: Union[str, Sequence[str], None] = "0009"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "materials",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("name", sa.String(200), nullable=False),
        sa.Column("original_filename", sa.String(255), nullable=True),
        sa.Column("stored_filename", sa.String(64), nullable=False),
        sa.Column("media_type", sa.String(50), nullable=False),
        sa.Column("size_bytes", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint("length(trim(name)) > 0", name="ck_materials_name_not_blank"),
        sa.CheckConstraint("size_bytes > 0", name="ck_materials_size_positive"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], name="fk_materials_user_id_users", ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id", name="pk_materials"),
        sa.UniqueConstraint("stored_filename", name="uq_materials_stored_filename"),
    )
    op.create_index("ix_materials_user_id", "materials", ["user_id"])


def downgrade() -> None:
    op.drop_index("ix_materials_user_id", table_name="materials")
    op.drop_table("materials")
