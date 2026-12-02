"""DABAR: harvest the openaire_data set

Revision ID: 0007_dabar_set_openaire_data
Revises: 0006_add_cern
Create Date: 2026-12-02 10:00:00

"""

from typing import Sequence, Union

from alembic import op

# revision identifiers, used by Alembic.
revision: str = '0007_dabar_set_openaire_data'
down_revision: Union[str, Sequence[str], None] = '0006_add_cern'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Change the OAI-PMH set of the DABAR endpoint from 'openaire' to 'openaire_data'."""

    # jsonb_set only replaces the "set" key, all other harvest_params stay untouched.
    op.execute(
        """
        UPDATE endpoints
        SET harvest_params = jsonb_set(harvest_params, '{set}', '["openaire_data"]'::jsonb)
        WHERE name = 'DABAR';
        """
    )


def downgrade() -> None:
    """Restore the previous OAI-PMH set 'openaire' for the DABAR endpoint."""

    op.execute(
        """
        UPDATE endpoints
        SET harvest_params = jsonb_set(harvest_params, '{set}', '["openaire"]'::jsonb)
        WHERE name = 'DABAR';
        """
    )
