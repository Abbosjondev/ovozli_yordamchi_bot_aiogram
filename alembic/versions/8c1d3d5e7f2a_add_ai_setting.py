"""add ai setting

Revision ID: 8c1d3d5e7f2a
Revises: ee10cf45e203
Create Date: 2026-05-02 17:45:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "8c1d3d5e7f2a"
down_revision: Union[str, Sequence[str], None] = "ee10cf45e203"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("users", sa.Column("ai_enabled", sa.Boolean(), server_default="true", nullable=False))


def downgrade() -> None:
    op.drop_column("users", "ai_enabled")
