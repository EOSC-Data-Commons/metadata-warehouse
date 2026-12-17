"""One-off copy of `record_files` from the (old) file DB to the dataset DB (used by the Airflow DAG
`warehouse_migrate_record_files`). Run it once after the Alembic migration `0009_record_files`, then drop the file DB.

Differences between the two tables:

* the file DB identifies the endpoint of a file by its `harvest_url`, the dataset DB by `endpoint_id`. The harvest url
  is translated with `endpoints.harvest_url`. Rows of a harvest url that no endpoint has (anymore) are not copied.
* a file row is only copied if the dataset DB has the record (`endpoint_id`, `record_identifier`) it belongs to.
  Rows of records that do not exist (anymore) are not copied. They can be recomputed by the `filemeta` indexing.
* the files of a record are copied all or nothing: if the record already has file rows in the dataset DB (e.g. because
  `filemeta` ran in the meantime), the record is skipped. This keeps the copy safe to repeat and never brings back
  files that a newer extraction removed.

`id`, `created_at` and `updated_at` are copied unchanged. The file DB is only read.
"""

import logging
from typing import Any

import psycopg
from psycopg.rows import dict_row

from config.postgres_config import PostgresConfig

logger = logging.getLogger(__name__)

# the columns of the file DB that are copied unchanged, in the order of the dataset DB (without endpoint_id)
COLUMNS = (
    'id',
    'record_identifier',
    'file_identifier',
    'file_name',
    'file_information_method',
    'identifier_type',
    'identifier_granularity',
    'file_type',
    'file_size',
    'checksum_type',
    'checksum_value',
    'file_version',
    'download_url',
    'file_created_at',
    'file_last_modified_at',
    'created_at',
    'updated_at',
)

_SELECT_SOURCE_ENDPOINTS = """
    SELECT harvest_url, count(*) AS file_rows
    FROM record_files
    GROUP BY harvest_url
    ORDER BY harvest_url
"""

_SELECT_ENDPOINTS = """
    SELECT id, harvest_url
    FROM endpoints
    WHERE harvest_url = ANY(%s::text[])
"""

# Keyset pagination on the records of one endpoint: a batch has all file rows of `limit` records (a record is never
# split between two batches). Served by the unique key (harvest_url, record_identifier, file_identifier).
_SELECT_SOURCE_BATCH = f"""
    WITH keys AS (
        SELECT record_identifier
        FROM record_files
        WHERE harvest_url = %(harvest_url)s AND record_identifier > %(after)s
        GROUP BY record_identifier
        ORDER BY record_identifier
        LIMIT %(limit)s
    )
    SELECT {', '.join(f'f.{column}' for column in COLUMNS)}
    FROM record_files f
    JOIN keys k ON k.record_identifier = f.record_identifier
    WHERE f.harvest_url = %(harvest_url)s
    ORDER BY f.record_identifier, f.file_identifier
"""

# Which of the records exist in the dataset DB, and which of them already have file rows
_SELECT_RECORD_STATE = """
    SELECT r.record_identifier,
           EXISTS (
               SELECT 1
               FROM record_files f
               WHERE f.endpoint_id = r.endpoint_id AND f.record_identifier = r.record_identifier
           ) AS has_files
    FROM records r
    WHERE r.endpoint_id = %s AND r.record_identifier = ANY(%s::text[])
"""

_INSERT = """
    INSERT INTO record_files (
        id,
        endpoint_id,
        record_identifier,
        file_identifier,
        file_name,
        file_information_method,
        identifier_type,
        identifier_granularity,
        file_type,
        file_size,
        checksum_type,
        checksum_value,
        file_version,
        download_url,
        file_created_at,
        file_last_modified_at,
        created_at,
        updated_at
    ) VALUES (
        %s, %s::uuid, %s, %s, %s, %s,
        %s::file_identifier_type,
        %s::identifier_granularity_level,
        %s, %s,
        %s::checksum_algorithm,
        %s, %s, %s, %s, %s, %s, %s
    )
"""


def list_endpoints(source_db: str, batch_size: int, dry_run: bool) -> list[dict[str, Any]]:
    """One entry per harvest url of the file DB, with the `endpoint_id` of the dataset DB (None: no such endpoint)."""
    with psycopg.connect(
        **PostgresConfig(db=source_db).read_only_connection_params, row_factory=dict_row, autocommit=True
    ) as source:
        source_endpoints = source.execute(_SELECT_SOURCE_ENDPOINTS).fetchall()

    harvest_urls = [row['harvest_url'] for row in source_endpoints]
    with psycopg.connect(**PostgresConfig().read_only_connection_params, row_factory=dict_row) as dataset:
        endpoint_ids = {
            row['harvest_url']: str(row['id']) for row in dataset.execute(_SELECT_ENDPOINTS, (harvest_urls,)).fetchall()
        }

    return [
        {
            'harvest_url': row['harvest_url'],
            'endpoint_id': endpoint_ids.get(row['harvest_url']),
            'source_rows': row['file_rows'],
            'source_db': source_db,
            'batch_size': batch_size,
            'dry_run': dry_run,
        }
        for row in source_endpoints
    ]


def new_stats(item: dict[str, Any]) -> dict[str, Any]:
    return {
        'harvest_url': item['harvest_url'],
        'endpoint_found': item['endpoint_id'] is not None,
        'source_rows': item['source_rows'],
        # rows of a harvest url without endpoint
        'rows_without_endpoint': 0,
        'records': 0,
        'records_copied': 0,
        'records_without_record': 0,
        'records_already_present': 0,
        # with dry_run: the rows that would be copied
        'rows_copied': 0,
        'rows_without_record': 0,
        'rows_already_present': 0,
    }


def group_by_record(rows: list[dict[str, Any]]) -> dict[str, list[dict[str, Any]]]:
    """The file rows of a batch per `record_identifier` (in the order of the rows)."""
    groups: dict[str, list[dict[str, Any]]] = {}
    for row in rows:
        groups.setdefault(row['record_identifier'], []).append(row)

    return groups


def insert_values(endpoint_id: str, row: dict[str, Any]) -> tuple[Any, ...]:
    """Parameters of `_INSERT`: the row of the file DB with `endpoint_id` as second value."""
    values = [row[column] for column in COLUMNS]
    return values[0], endpoint_id, *values[1:]


def copy_batch(
    dataset: psycopg.Connection[Any],
    endpoint_id: str,
    rows: list[dict[str, Any]],
    stats: dict[str, Any],
    dry_run: bool,
) -> None:
    """Copies the file rows of one batch of records (all or nothing per batch) and updates `stats`."""
    groups = group_by_record(rows)

    state_rows = dataset.execute(_SELECT_RECORD_STATE, (endpoint_id, list(groups))).fetchall()
    has_files = {row['record_identifier']: row['has_files'] for row in state_rows}

    to_copy: list[dict[str, Any]] = []
    for identifier, files in groups.items():
        stats['records'] += 1

        if identifier not in has_files:
            stats['records_without_record'] += 1
            stats['rows_without_record'] += len(files)
        elif has_files[identifier]:
            stats['records_already_present'] += 1
            stats['rows_already_present'] += len(files)
        else:
            stats['records_copied'] += 1
            stats['rows_copied'] += len(files)
            to_copy.extend(files)

    if to_copy and not dry_run:
        with dataset.transaction():
            with dataset.cursor() as cur:
                cur.executemany(_INSERT, [insert_values(endpoint_id, row) for row in to_copy])


def copy_endpoint(item: dict[str, Any]) -> dict[str, Any]:
    """Copies the file rows of one harvest url of the file DB, in batches of `item['batch_size']` records."""
    stats = new_stats(item)

    if item['endpoint_id'] is None:
        logger.warning(
            f'{item["harvest_url"]}: no endpoint with this harvest url, {item["source_rows"]} rows not copied'
        )
        stats['rows_without_endpoint'] = item['source_rows']
        return stats

    source_params = PostgresConfig(db=item['source_db']).read_only_connection_params

    with (
        psycopg.connect(**source_params, row_factory=dict_row, autocommit=True) as source,
        psycopg.connect(**PostgresConfig().connection_params, row_factory=dict_row, autocommit=True) as dataset,
    ):
        last_identifier = ''
        while True:
            query = {'harvest_url': item['harvest_url'], 'after': last_identifier, 'limit': item['batch_size']}
            rows = source.execute(_SELECT_SOURCE_BATCH, query).fetchall()
            if not rows:
                break
            last_identifier = rows[-1]['record_identifier']

            copy_batch(dataset, item['endpoint_id'], rows, stats, item['dry_run'])

    logger.info(f'{item["harvest_url"]}: {stats["records"]} records, {stats["rows_copied"]} rows copied')
    return stats


_SUMMED = (
    'source_rows',
    'rows_without_endpoint',
    'records',
    'records_copied',
    'records_without_record',
    'records_already_present',
    'rows_copied',
    'rows_without_record',
    'rows_already_present',
)


def format_stats(stats: dict[str, Any]) -> str:
    if not stats['endpoint_found']:
        return (
            f'{stats["harvest_url"]}\n'
            f'  NO ENDPOINT with this harvest url: {stats["rows_without_endpoint"]} rows not copied'
        )

    return (
        f'{stats["harvest_url"]}\n'
        f'  source rows: {stats["source_rows"]}, records: {stats["records"]}\n'
        f'  copied: {stats["records_copied"]} records, {stats["rows_copied"]} rows\n'
        f'  not copied, record does not exist: {stats["records_without_record"]} records, '
        f'{stats["rows_without_record"]} rows\n'
        f'  not copied, record already has files: {stats["records_already_present"]} records, '
        f'{stats["rows_already_present"]} rows'
    )


def format_report(results: list[dict[str, Any]], dry_run: bool) -> str:
    """Report of all harvest urls and the total."""
    total = {key: sum(stats[key] for stats in results) for key in _SUMMED}
    without_endpoint = [stats['harvest_url'] for stats in results if not stats['endpoint_found']]

    blocks = [format_stats(stats) for stats in results] or ['The file DB has no record_files rows']
    blocks.append(
        f'TOTAL{" (DRY RUN, nothing was written)" if dry_run else ""} ({len(results)} harvest urls): '
        f'source rows: {total["source_rows"]}, '
        f'copied: {total["rows_copied"]} rows ({total["records_copied"]} records), '
        f'record does not exist: {total["rows_without_record"]} rows, '
        f'record already has files: {total["rows_already_present"]} rows, '
        f'no endpoint: {total["rows_without_endpoint"]} rows'
    )
    if without_endpoint:
        blocks.append(f'Harvest urls without endpoint ({len(without_endpoint)}): {", ".join(without_endpoint)}')

    return '\n\n'.join(blocks)
