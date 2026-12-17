"""multi_service_monitoring

Revision ID: e5f6a7b8c9d0
Revises: d4e5f6a7b8c9
Create Date: 2026-12-17 11:24:00.000000
"""

from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa


revision: str = "e5f6a7b8c9d0"
down_revision: Union[str, None] = "d4e5f6a7b8c9"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("nodes", sa.Column("description", sa.Text(), nullable=True))
    op.add_column("nodes", sa.Column("is_paused", sa.Boolean(), nullable=False, server_default=sa.false()))
    op.add_column("nodes", sa.Column("owner_id", sa.Uuid(), nullable=True))
    op.create_foreign_key("fk_nodes_owner_id_users", "nodes", "users", ["owner_id"], ["id"], ondelete="SET NULL")


def downgrade() -> None:
    op.drop_constraint("fk_nodes_owner_id_users", "nodes", type_="foreignkey")
    op.drop_column("nodes", "owner_id")
    op.drop_column("nodes", "is_paused")
    op.drop_column("nodes", "description")
