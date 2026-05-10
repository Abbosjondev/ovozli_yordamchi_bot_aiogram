"""add processed messages

Revision ID: a9b7c3d4e5f6
Revises: 427eadedfde0
Create Date: 2026-05-02 18:20:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "a9b7c3d4e5f6"
down_revision: Union[str, Sequence[str], None] = "427eadedfde0"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "processed_messages",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("chat_id", sa.BigInteger(), nullable=False),
        sa.Column("message_id", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("chat_id", "message_id", name="uq_processed_messages_chat_message"),
    )
    op.create_index(op.f("ix_processed_messages_chat_id"), "processed_messages", ["chat_id"], unique=False)


def downgrade() -> None:
    op.drop_index(op.f("ix_processed_messages_chat_id"), table_name="processed_messages")
    op.drop_table("processed_messages")
