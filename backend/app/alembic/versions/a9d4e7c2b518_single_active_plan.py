"""keep a single active plan per client

Revision ID: a9d4e7c2b518
Revises: c8e1a5f7b302
Create Date: 2026-12-30

Data only. The newest active plan of each client stays — it is the one the
portal was already showing — and the older ones are archived.
"""

from typing import Sequence, Union

from alembic import op

revision: str = "a9d4e7c2b518"
down_revision: Union[str, Sequence[str], None] = "c8e1a5f7b302"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    for table in ("training_plans", "diet_plans"):
        op.execute(f"""
            UPDATE {table} SET status = 'ARCHIVED'
            WHERE status = 'ACTIVE'
              AND client_id IS NOT NULL
              AND id NOT IN (
                  SELECT DISTINCT ON (client_id) id FROM {table}
                  WHERE status = 'ACTIVE' AND client_id IS NOT NULL
                  ORDER BY client_id, created_at DESC
              )
            """)


def downgrade() -> None:
    # Which plans were active before cannot be known, so nothing to restore.
    pass
