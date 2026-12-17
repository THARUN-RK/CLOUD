"""dual_render_monitoring_fields

Revision ID: d4e5f6a7b8c9
Revises: af2d8894352b
Create Date: 2026-12-17 10:53:00.000000
"""

from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa


revision: str = "d4e5f6a7b8c9"
down_revision: Union[str, None] = "af2d8894352b"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("nodes", sa.Column("service_url", sa.String(length=512), nullable=True))
    op.add_column("nodes", sa.Column("last_success_probe_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("nodes", sa.Column("last_failure_probe_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("nodes", sa.Column("last_telemetry_at", sa.DateTime(timezone=True), nullable=True))


def downgrade() -> None:
    op.drop_column("nodes", "last_telemetry_at")
    op.drop_column("nodes", "last_failure_probe_at")
    op.drop_column("nodes", "last_success_probe_at")
    op.drop_column("nodes", "service_url")
