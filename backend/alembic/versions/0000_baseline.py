"""Baseline schema.

Creates every table from the SQLAlchemy models, so the schema is always correct for the target
dialect (native UUID/JSONB on PostgreSQL, CHAR/TEXT on SQLite). Add later migrations on top of this
revision with explicit ``op.*`` operations.

Revision ID: 0000_baseline
Revises:
Create Date: 2026-12-10
"""
from typing import Sequence, Union

from alembic import op

import app.models  # noqa: F401  (registers every model on Base.metadata)
from app.core.database import Base

revision: str = "0000_baseline"
down_revision: Union[str, None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    Base.metadata.create_all(bind=op.get_bind(), checkfirst=True)


def downgrade() -> None:
    Base.metadata.drop_all(bind=op.get_bind())
