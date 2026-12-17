"""Harvest runs: track the harvested set

Revision ID: 0009_harvest_run_set_name
Revises: 0008_mddb_rest_v2
Create Date: 2026-12-16 12:00:00

"""

from typing import Sequence, Union

import sqlalchemy as sa

from alembic import op

# revision identifiers, used by Alembic.
revision: str = '0009_harvest_run_set_name'
down_revision: Union[str, Sequence[str], None] = '0008_mddb_rest_v2'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Track the harvested set on each harvest run.

    Endpoints with multiple sets get one harvest run per set, so the previous
    'one open run per endpoint' constraint becomes 'one open run per endpoint
    and set' (plus 'one open run per endpoint' for runs without a set).
    """
    op.add_column(
        'harvest_runs',
        sa.Column(
            'set_name',
            sa.VARCHAR(255),
            nullable=True,
            comment='OAI-PMH set this run harvests; NULL when the endpoint is harvested without a set filter',
        ),
    )

    op.drop_index('harvest_runs_open_endpoint_unique', table_name='harvest_runs')

    op.create_index(
        'harvest_runs_open_endpoint_set_unique',
        'harvest_runs',
        ['endpoint_id', 'set_name'],
        unique=True,
        postgresql_where=sa.text("status = 'open' AND set_name IS NOT NULL"),
    )
    op.create_index(
        'harvest_runs_open_endpoint_no_set_unique',
        'harvest_runs',
        ['endpoint_id'],
        unique=True,
        postgresql_where=sa.text("status = 'open' AND set_name IS NULL"),
    )


def downgrade() -> None:
    """Go back to one open harvest run per endpoint, without set tracking."""
    # keep only the newest open run per endpoint, so the previous unique index
    # on open runs per endpoint can be recreated
    op.execute(
        """
        UPDATE harvest_runs hr
        SET status = 'failed'
        WHERE hr.status = 'open'
          AND hr.id NOT IN (
              SELECT DISTINCT ON (endpoint_id) id
              FROM harvest_runs
              WHERE status = 'open'
              ORDER BY endpoint_id, until_date DESC
          )
        """
    )

    op.drop_index('harvest_runs_open_endpoint_set_unique', table_name='harvest_runs')
    op.drop_index('harvest_runs_open_endpoint_no_set_unique', table_name='harvest_runs')

    op.create_index(
        'harvest_runs_open_endpoint_unique',
        'harvest_runs',
        ['endpoint_id'],
        unique=True,
        postgresql_where=sa.text("status = 'open'"),
    )

    op.drop_column('harvest_runs', 'set_name')
