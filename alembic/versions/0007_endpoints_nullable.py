"""Endpoints is_active nullable

Revision ID: 0007_endpoints_nullable
Revises: 0006_add_cern
Create Date: 2026-11-10 13:45:00

"""

from typing import Sequence, Union

from alembic import op

# revision identifiers, used by Alembic.
revision: str = '0007_endpoints_nullable'
down_revision: Union[str, Sequence[str], None] = '0006_add_cern'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Allow NULL in endpoints.is_active: NULL means waiting for approval (used by the onboarding API)."""

    op.execute('ALTER TABLE endpoints ALTER COLUMN is_active DROP NOT NULL')


def downgrade() -> None:
    """Restore NOT NULL, approving endpoints that are still waiting."""

    op.execute('UPDATE endpoints SET is_active = true WHERE is_active IS NULL')
    op.execute('ALTER TABLE endpoints ALTER COLUMN is_active SET NOT NULL')
