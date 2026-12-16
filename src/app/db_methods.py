import os
from datetime import timedelta
from json import JSONDecodeError
from typing import Any, Optional
from uuid import UUID

import psycopg
from fastapi import HTTPException
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb

from app.api_classes import (
    DependencyNotHarvestedError,
    EndpointConfig,
    EndpointCreateRequest,
    EndpointResponse,
    EndpointUpdateRequest,
    HarvestEventCreateRequest,
    HarvestEventCreateResponse,
    HarvestParams,
    HarvestRun,
    HarvestRunCloseRequest,
    HarvestRunCloseResponse,
    HarvestRunCreateResponse,
    HarvestRunGetResponse,
    RepositoryCreateRequest,
    RepositoryResponse,
)
from config.postgres_config import PostgresConfig
from logger.setup_logger import logger

postgres_config: PostgresConfig = PostgresConfig()
connection_params = postgres_config.connection_params

DEFAULT_PROTOCOL = 'OAI-PMH'
DEFAULT_FORMAT = 'XML'

# Generic DataCite path for a record's own DOI identifier — not endpoint-specific,
# since this is a fixed part of the DataCite schema, not a per-dependency config.
DATACITE_OWN_DOI_XPATH = '/oai:record//datacite:identifier[@identifierType="DOI"]/text()'
DATACITE_NAMESPACES = '{{oai, http://www.openarchives.org/OAI/2.0/},{datacite, http://datacite.org/schema/kernel-4}}'


BATCH_SIZE_DEFAULT = 125
batch_size_raw = os.environ.get('CELERY_BATCH_SIZE', BATCH_SIZE_DEFAULT)

try:
    BATCH_SIZE = int(batch_size_raw)
except (TypeError, ValueError):
    raise ValueError('CELERY_BATCH_SIZE should be an integer')


def get_latest_harvest_run_in_db(
    harvest_url: Optional[str] = None,
    only_active: bool = False,
    respect_schedule: bool = False,
) -> HarvestRunGetResponse:
    """
    Returns endpoints and their latest harvest run (if any).

    Each result includes a `should_be_harvested` flag indicating whether
    the endpoint is active and its harvest_schedule interval has elapsed
    since the last run (or has never been run).

    Parameters
    ----------
    harvest_url : Optional[str]
        If provided, filters results to the single endpoint with this URL.
    only_active : bool
        If True, only return endpoints where is_active = TRUE.
    respect_schedule : bool
        If True, only return endpoints where the harvest_schedule interval
        has elapsed since the last harvest run's until_date.

    Returns
    -------
    HarvestRunGetResponse
        Contains a list of HarvestRun objects. Empty list if no endpoints
        match the given filters.
    """

    schedule_condition = """
    (
        hr.until_date IS NULL
        OR NOW() >= hr.until_date + e.harvest_schedule
    )
    """

    with psycopg.connect(**connection_params, row_factory=dict_row) as conn:
        cur = conn.cursor()

        filters: list[str] = []
        params: list[Any] = []

        if harvest_url is not None:
            filters.append('e.harvest_url = %s')
            params.append(harvest_url)

        if only_active:
            filters.append('e.is_active = TRUE')

        if respect_schedule:
            filters.append(schedule_condition)

        where_clause = ''
        if filters:
            where_clause = 'WHERE ' + ' AND '.join(filters)

        query = f"""
        SELECT
            e.harvest_url,
            e.depends_on_endpoint_id,
            e.is_active,
            e.harvest_schedule,
            hr.id,
            hr.status,
            hr.from_date,
            hr.until_date,
            hr.started_at,
            hr.completed_at,
            (
                e.is_active = TRUE
                AND {schedule_condition}
            ) AS should_be_harvested

        FROM endpoints e

        LEFT JOIN LATERAL (
            SELECT
                id,
                status,
                from_date,
                until_date,
                started_at,
                completed_at
            FROM harvest_runs
            WHERE endpoint_id = e.id
            ORDER BY until_date DESC
            LIMIT 1
        ) hr ON TRUE

        {where_clause}
        """

        cur.execute(query, params)
        rows = cur.fetchall()

        harvest_runs = [
            HarvestRun(
                id=str(r['id']) if r['id'] else None,
                status=r['status'],
                harvest_url=r['harvest_url'],
                depends_on_endpoint_id=str(r['depends_on_endpoint_id']) if r['depends_on_endpoint_id'] else None,
                from_date=r['from_date'],
                until_date=r['until_date'],
                started_at=r['started_at'],
                completed_at=r['completed_at'],
                should_be_harvested=r['should_be_harvested'],
            )
            for r in rows
        ]

        return HarvestRunGetResponse(harvest_runs=harvest_runs)


def create_harvest_run_in_db(harvest_url: str) -> HarvestRunCreateResponse:
    """
    Creates a new entry in harvest_runs and returns its id.

    :param harvest_url: The new entry to be created.
    """

    with psycopg.connect(**connection_params, row_factory=dict_row) as conn:
        cur = conn.cursor()
        # TODO: only allow one open harvest run per endpoint
        # TODO check (in one transaction):
        # - an open harvest run exists for the given endpoint
        # - only create a new harvest run if all previous are closed, if any

        # https://stackoverflow.com/questions/15710162/conditional-insert-into-statement-in-postgres/15710289
        res = cur.execute(
            """
            INSERT INTO harvest_runs
                (endpoint_id, status, from_date)
                select 
                (SELECT id FROM endpoints WHERE harvest_url = %s),
                'open',
                (SELECT until_date 
     FROM harvest_runs hr
     JOIN endpoints e ON hr.endpoint_id = e.id
     WHERE e.harvest_url = %s 
       AND hr.status = 'closed' 
     ORDER BY hr.until_date DESC 
     LIMIT 1)
            """,
            (harvest_url, harvest_url),
        )

        logger.debug(f'insert operation state: {res}')

        cur.execute(
            """SELECT hr.id, hr.from_date, hr.until_date, e.id AS endpoint_id,
                      e.name, e.harvest_url, e.harvest_params, e.protocol, r.code,
                      e.depends_on_endpoint_id, e.dependency_xpath, e.dependency_match_pattern, e.dependency_static_dois
                    FROM harvest_runs hr
                    JOIN endpoints e ON hr.endpoint_id = e.id
                    JOIN repositories r ON e.repository_id = r.id
                    WHERE hr.status = 'open' and e.harvest_url = %s
                    LIMIT 1
                    """,
            [harvest_url],
        )
        new_harvest_run = cur.fetchone()

        if new_harvest_run is None:
            raise Exception(f'Harvest run could not be created')

        logger.debug(f'{new_harvest_run}')

        master_set_identifiers: list[str] | None = None
        depends_on_endpoint_id = new_harvest_run['depends_on_endpoint_id']

        if depends_on_endpoint_id is not None:
            # Ensure the master endpoint has actually been harvested at least once.
            cur.execute(
                """
                select
                    e.name as master_endpoint_name,
                    exists (
                        select 1
                        from harvest_runs hr
                        where hr.endpoint_id = e.id
                          and hr.status = 'closed'
                    ) as has_closed_run
                from endpoints e
                where e.id = %s
                """,
                [depends_on_endpoint_id],
            )
            row = cur.fetchone()

            if not row or not row['has_closed_run']:
                master_endpoint_name = row['master_endpoint_name'] if row else depends_on_endpoint_id
                raise DependencyNotHarvestedError(
                    f"Endpoint '{new_harvest_run['harvest_url']}' depends on master endpoint "
                    f"'{master_endpoint_name}', which has no completed harvest yet.",
                    master_endpoint_name,
                )

            # master_related_identifiers: everything the master endpoint has ever
            # referenced (matching dependency_match_pattern), across ALL its closed
            # runs, since harvesting is incremental.
            #
            # already_harvested_dois: DOIs this (dependent) endpoint has already
            # harvested itself, across ALL its own closed runs — so we don't
            # re-request records it already has.
            #
            # Final result: master-referenced identifiers NOT already harvested.
            cur.execute(
                """
                with candidate_identifiers as (
                    select related_identifier
                    from harvest_runs hr
                    join harvest_events he on he.harvest_run_id = hr.id
                    cross join lateral unnest(
                        (xpath(
                            %(dependency_xpath)s,
                            he.raw_metadata,
                            %(namespaces)s
                        ))::text[]
                    ) AS related_identifier
                    where hr.endpoint_id = %(master_endpoint_id)s
                      and hr.status = 'closed'
                      and he.is_deleted = false
                      and related_identifier ilike %(match_pattern)s

                    union

                    select unnest(%(static_dois)s::text[]) as related_identifier
                ),
                already_harvested_dois as (
                    select distinct doi
                    from harvest_runs hr
                    join harvest_events he on he.harvest_run_id = hr.id
                    cross join lateral unnest(
                        (xpath(
                            %(own_doi_xpath)s,
                            he.raw_metadata,
                            %(namespaces)s
                        ))::text[]
                    ) AS doi
                    where hr.endpoint_id = %(self_endpoint_id)s
                      and hr.status = 'closed'
                      and he.is_deleted = false
                )
                select distinct ci.related_identifier
                from candidate_identifiers ci
                where not exists (
                    select 1
                    from already_harvested_dois ahd
                    where lower(regexp_replace(ahd.doi, '^https?://(dx\\.)?doi\\.org/', ''))
                        = lower(regexp_replace(ci.related_identifier, '^https?://(dx\\.)?doi\\.org/', ''))
                )
                """,
                {
                    'dependency_xpath': new_harvest_run['dependency_xpath'],
                    'namespaces': DATACITE_NAMESPACES,
                    'master_endpoint_id': depends_on_endpoint_id,
                    'match_pattern': new_harvest_run['dependency_match_pattern'],
                    'static_dois': new_harvest_run['dependency_static_dois'] or [],
                    'own_doi_xpath': DATACITE_OWN_DOI_XPATH,
                    'self_endpoint_id': new_harvest_run['endpoint_id'],
                },
            )
            master_set_identifiers = [row['related_identifier'] for row in cur.fetchall()]
            logger.debug(f'found {len(master_set_identifiers)} new master set identifiers to fetch')

        return HarvestRunCreateResponse(
            id=str(new_harvest_run['id']),
            from_date=new_harvest_run['from_date'],
            until_date=new_harvest_run['until_date'],
            endpoint_config=EndpointConfig(
                name=new_harvest_run['name'],
                harvest_url=new_harvest_run['harvest_url'],
                code=new_harvest_run['code'],
                protocol=new_harvest_run['protocol'],
                harvest_params=HarvestParams(
                    metadata_prefix=new_harvest_run['harvest_params'].get('metadata_prefix'),
                    set=new_harvest_run['harvest_params'].get('set'),
                    additional_metadata_params=new_harvest_run['harvest_params'].get('additional_metadata_params'),
                ),
            ),
            master_set_identifiers=master_set_identifiers,  # [0:51] if master_set_identifiers is not None else None,
        )


def close_harvest_run_in_db(
    harvest_run: HarvestRunCloseRequest,
) -> HarvestRunCloseResponse:
    with psycopg.connect(**connection_params, row_factory=dict_row) as conn:
        cur = conn.cursor()

        state = 'closed' if harvest_run.success else 'failed'

        cur.execute(
            """
            UPDATE harvest_runs
            SET status = %s, started_at = %s, completed_at = %s 
            WHERE id = %s and status = 'open'
        """,
            (state, harvest_run.started_at, harvest_run.completed_at, harvest_run.id),
        )

        cur.execute(
            """
            SELECT id 
            FROM harvest_runs
            WHERE id = %s and status != 'open'
        """,
            [harvest_run.id],
        )

        closed_harvest_run = cur.fetchone()

        if closed_harvest_run is None:
            raise Exception(f'Harvest run could not be closed')

        return HarvestRunCloseResponse(id=harvest_run.id)


def create_harvest_events_bulk_in_db(
    harvest_events: list[HarvestEventCreateRequest],
) -> list[HarvestEventCreateResponse]:
    """
    Creates multiple records in table harvest_events in a single transaction.
    """
    with psycopg.connect(**connection_params, row_factory=dict_row) as conn:
        cur = conn.cursor()

        cur.executemany(
            """
            INSERT INTO harvest_events 
                (record_identifier,
                datestamp, 
                raw_metadata,
                additional_metadata,
                repository_id, 
                endpoint_id,  
                metadata_protocol,
                metadata_format,
                harvest_run_id,
                is_deleted
                ) 
            VALUES ( 
                %s,
                %s, 
                XMLPARSE(DOCUMENT %s), 
                %s,
                (SELECT id from repositories WHERE code=%s),
                (SELECT id from endpoints WHERE harvest_url=%s), 
                %s,
                %s,
                (SELECT id FROM harvest_runs WHERE id = %s and status = 'open'),
                %s
                )
            RETURNING id
            """,
            [
                (
                    he.record_identifier,
                    he.datestamp,
                    he.raw_metadata,
                    he.additional_metadata,
                    he.repo_code,
                    he.harvest_url,
                    DEFAULT_PROTOCOL,
                    DEFAULT_FORMAT,
                    he.harvest_run_id,
                    he.is_deleted,
                )
                for he in harvest_events
            ],
            returning=True,
        )

        ids = []
        for _ in harvest_events:
            row = cur.fetchone()
            if row is None:
                raise Exception(f'Expected id for harvest event but got None')
            ids.append(row['id'])
            cur.nextset()

        if len(ids) != len(harvest_events):
            raise Exception(f'Only {len(ids)}/{len(harvest_events)} harvest events were registered')

        return [HarvestEventCreateResponse(id=str(id)) for id in ids]


def get_config_from_db() -> list[EndpointConfig]:
    """
    Returns the config for the available endpoints.
    """
    endpoints: list[EndpointConfig] = []

    try:
        with psycopg.connect(**connection_params, row_factory=dict_row) as conn:
            cur = conn.cursor()

            cur.execute("""
SELECT 
    e.name, 
    e.harvest_url, 
    e.harvest_params, 
    e.protocol, 
    r.code
FROM endpoints e
JOIN repositories r ON e.repository_id = r.id
            """)
            for doc in cur.fetchall():
                endpoints.append(
                    EndpointConfig(
                        name=doc['name'],
                        harvest_url=doc['harvest_url'],
                        code=doc['code'],
                        protocol=doc['protocol'],
                        harvest_params=HarvestParams(
                            metadata_prefix=doc['harvest_params'].get('metadata_prefix'),
                            set=doc['harvest_params'].get('set'),
                            additional_metadata_params=doc['harvest_params'].get('additional_metadata_params'),
                        ),
                    )
                )

        return endpoints
    except JSONDecodeError as e:
        logger.exception(f'Parsing of harvest_params failed: {e}')
        raise HTTPException(status_code=500, detail='Reading config failed.')
    except Exception as e:
        logger.exception(f'An error occurred when reading config: {e}')
        raise HTTPException(status_code=500, detail=str(e))


# Columns of the endpoints table returned by the repositories/endpoints routes.
ENDPOINT_COLUMNS = """
    id, repository_id, name, description, harvest_url, protocol,
    scientific_discipline, harvest_params, is_active, created_at, updated_at
"""


def get_repositories_from_db() -> list[RepositoryResponse]:
    """Returns all repositories (the owners that endpoints belong to), ordered by code."""
    with psycopg.connect(**connection_params, row_factory=dict_row) as conn:
        cur = conn.cursor()
        cur.execute('SELECT id, name, code, description, base_url FROM repositories ORDER BY code')
        return [RepositoryResponse(**row) for row in cur.fetchall()]


def create_repository_in_db(repository: RepositoryCreateRequest) -> RepositoryResponse:
    """Creates a new repository and returns it."""
    with psycopg.connect(**connection_params, row_factory=dict_row) as conn:
        cur = conn.cursor()
        cur.execute(
            'INSERT INTO repositories (name, code, description, base_url) VALUES (%s, %s, %s, %s) '
            'RETURNING id, name, code, description, base_url',
            (repository.name, repository.code, repository.description, repository.base_url),
        )
        row = cur.fetchone()
    if row is None:
        raise RuntimeError('INSERT ... RETURNING returned no row')
    return RepositoryResponse(**row)


def get_endpoints_from_db() -> list[EndpointResponse]:
    """Returns all endpoints."""
    with psycopg.connect(**connection_params, row_factory=dict_row) as conn:
        cur = conn.cursor()
        cur.execute(f'SELECT {ENDPOINT_COLUMNS} FROM endpoints')
        return [EndpointResponse(**row) for row in cur.fetchall()]


def create_endpoint_in_db(endpoint: EndpointCreateRequest) -> EndpointResponse:
    """Creates a new endpoint and returns it."""
    with psycopg.connect(**connection_params, row_factory=dict_row) as conn:
        cur = conn.cursor()
        cur.execute(
            f"""
            INSERT INTO endpoints
                (repository_id, name, description, harvest_url, protocol, scientific_discipline,
                 harvest_params, harvest_schedule, is_active)
            VALUES (%s, %s, %s, %s, %s::harvest_protocol, %s, %s, %s, %s)
            RETURNING {ENDPOINT_COLUMNS}
            """,
            (
                endpoint.repository_id,
                endpoint.name,
                endpoint.description,
                endpoint.harvest_url,
                endpoint.protocol,
                endpoint.scientific_discipline,
                Jsonb(endpoint.harvest_params.model_dump()),
                timedelta(days=endpoint.harvest_interval_days),
                endpoint.is_active,
            ),
        )
        row = cur.fetchone()
    if row is None:
        raise RuntimeError('INSERT ... RETURNING returned no row')
    return EndpointResponse(**row)


def update_endpoint_in_db(endpoint_id: UUID, changes: EndpointUpdateRequest) -> EndpointResponse:
    """Updates an endpoint and returns it.

    Only the fields present in the request are updated: an explicit null for
    is_active sets the endpoint back to "waiting for review", while an absent
    field is left unchanged.
    """
    assignments: list[str] = []
    params: list[Any] = []

    if 'is_active' in changes.model_fields_set:
        assignments.append('is_active = %s')
        params.append(changes.is_active)
    if 'description' in changes.model_fields_set:
        assignments.append('description = %s')
        params.append(changes.description)
    if 'harvest_params' in changes.model_fields_set and changes.harvest_params is not None:
        assignments.append('harvest_params = %s')
        params.append(Jsonb(changes.harvest_params.model_dump()))

    with psycopg.connect(**connection_params, row_factory=dict_row) as conn:
        cur = conn.cursor()
        if assignments:
            cur.execute(
                f"""
                UPDATE endpoints SET {', '.join(assignments)}
                WHERE id = %s
                RETURNING {ENDPOINT_COLUMNS}
                """,
                (*params, endpoint_id),
            )
        else:
            cur.execute(f'SELECT {ENDPOINT_COLUMNS} FROM endpoints WHERE id = %s', (endpoint_id,))
        row = cur.fetchone()

    if row is None:
        raise HTTPException(status_code=404, detail=f'Endpoint {endpoint_id} not found')
    return EndpointResponse(**row)
