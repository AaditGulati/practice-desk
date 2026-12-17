"""File bytes stored in Postgres (STORAGE_BACKEND=database).

Revision ID: 002_stored_files
Revises: 001_initial
Create Date: 2026-12-17
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "002_stored_files"
down_revision: Union[str, None] = "001_initial"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "stored_files",
        sa.Column("storage_key", sa.String(512), primary_key=True),
        sa.Column("data", sa.LargeBinary(), nullable=False),
        sa.Column("size_bytes", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )


def downgrade() -> None:
    op.drop_table("stored_files")
