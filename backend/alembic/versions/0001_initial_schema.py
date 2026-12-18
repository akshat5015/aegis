"""Initial AEGIS schema including pgvector document chunks and orchestration tables.

Revision ID: 0001_initial_schema
Revises:
Create Date: 2026-12-18
"""
from __future__ import annotations

from typing import Sequence, Union

from alembic import op

from app.database.session import Base
from app.models import entities  # noqa: F401

revision: str = "0001_initial_schema"
down_revision: Union[str, None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    bind = op.get_bind()
    if bind.dialect.name == "postgresql":
        op.execute("CREATE EXTENSION IF NOT EXISTS vector")
    Base.metadata.create_all(bind=bind)


def downgrade() -> None:
    bind = op.get_bind()
    Base.metadata.drop_all(bind=bind)
