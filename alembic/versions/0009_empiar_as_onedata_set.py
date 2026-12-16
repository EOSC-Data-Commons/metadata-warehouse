"""EMPIAR: remove dedicated endpoint/repository, harvest it as an Onedata set

Revision ID: 0009_empiar_as_onedata_set
Revises: 0008_mddb_rest_v2
Create Date: 2026-12-16 10:00:00

EMPIAR is no longer harvested through its own API endpoint (EMPIAR_API).
Instead, its records are served by the Onedata OAI-PMH endpoint in the set
below, so that set is added to the Onedata endpoint and the dedicated EMPIAR
endpoint and repository are removed.

WARNING: records, harvest_events and harvest_runs reference endpoints and
repositories with ON DELETE CASCADE, so everything that was harvested via the
EMPIAR endpoint is deleted together with it. The downgrade restores the EMPIAR
repository and endpoint configuration, but not this harvested data.

"""

from typing import Sequence, Union

from alembic import op

# revision identifiers, used by Alembic.
revision: str = '0009_empiar_as_onedata_set'
down_revision: Union[str, Sequence[str], None] = '0008_mddb_rest_v2'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

# OAI-PMH set of the Onedata endpoint that represents EMPIAR
EMPIAR_ONEDATA_SET = '7d3ed123395f96fac9626e46179f98e4ch99ab'


def upgrade() -> None:
    """Add the EMPIAR set to Onedata, then remove the EMPIAR endpoint and repository."""

    # Append the set to the existing "set" array of the Onedata endpoint.
    # Only the "set" key is touched, all other harvest_params stay untouched.
    # The WHERE clause makes this idempotent (the set is never added twice).
    op.execute(
        f"""
        UPDATE endpoints
        SET harvest_params = jsonb_set(
            harvest_params,
            '{{set}}',
            COALESCE(harvest_params->'set', '[]'::jsonb) || to_jsonb('{EMPIAR_ONEDATA_SET}'::text)
        )
        WHERE name = 'Onedata'
          AND NOT (
            COALESCE(harvest_params->'set', '[]'::jsonb) @> to_jsonb('{EMPIAR_ONEDATA_SET}'::text)
          );
        """
    )

    # Delete endpoint first because it references the repository
    op.execute(
        """
        DELETE FROM endpoints
        WHERE name = 'EMPIAR';
        """
    )

    op.execute(
        """
        DELETE FROM repositories
        WHERE code = 'EMPIAR';
        """
    )


def downgrade() -> None:
    """Restore the EMPIAR repository and endpoint, remove the EMPIAR set from Onedata."""

    # Remove the set from the "set" array of the Onedata endpoint, keep all other sets.
    op.execute(
        f"""
        UPDATE endpoints
        SET harvest_params = jsonb_set(
            harvest_params,
            '{{set}}',
            (
                SELECT COALESCE(jsonb_agg(s.elem), '[]'::jsonb)
                FROM jsonb_array_elements(harvest_params->'set') AS s(elem)
                WHERE s.elem <> to_jsonb('{EMPIAR_ONEDATA_SET}'::text)
            )
        )
        WHERE name = 'Onedata'
          AND COALESCE(harvest_params->'set', '[]'::jsonb) @> to_jsonb('{EMPIAR_ONEDATA_SET}'::text);
        """
    )

    # Re-create repository and endpoint as originally defined in seed.sql
    op.execute(
        """
        INSERT INTO repositories (
            name,
            code,
            description,
            base_url,
            is_active
        )
        VALUES (
            'Electron Microscopy Public Image Archive',
            'EMPIAR',
            'Public resource for raw images underpinning 3D cryo-EM maps and tomograms (themselves archived in EMDB)',
            'https://www.ebi.ac.uk/empiar/',
            true
        )
        ON CONFLICT (code) DO NOTHING;
        """
    )

    op.execute(
        """
        INSERT INTO endpoints (
            repository_id,
            name,
            harvest_url,
            protocol,
            scientific_discipline,
            is_active,
            harvest_params,
            harvest_schedule
        )
        SELECT
            r.id,
            'EMPIAR',
            'https://www.ebi.ac.uk/empiar/api/',
            'EMPIAR_API',
            'Multidisciplinary',
            true,
            '{"metadata_prefix": "oai_datacite"}',
            INTERVAL '1 week'
        FROM repositories r
        WHERE r.code = 'EMPIAR'
        ON CONFLICT (name) DO NOTHING;
        """
    )
