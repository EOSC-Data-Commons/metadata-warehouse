"""Sync the `records` table to a new OpenSearch index (used by the Airflow DAG `warehouse_opensearch_sync_index`).

Nothing is calculated here: `records.datacite_json` already holds the normalized document and `records.embeddings` the
embedding, which is exactly what the transform wrote to OpenSearch. The repository code and the harvest url are
read from the repository and the endpoint of the record. The table is only read, never written.

Old records (written before the doi column was removed) are normalized to the structure of the current transform:
`url` is the `records.url` column (which is also the document `_id`) and the legacy fields are removed.
"""

import json
import logging
import time
from pathlib import Path
from typing import Any, Callable

import psycopg
from opensearchpy import OpenSearch
from opensearchpy.exceptions import ConnectionError as OpenSearchConnectionError
from opensearchpy.helpers import bulk
from psycopg.rows import dict_row

from config.opensearch_config import OpenSearchConfig
from config.postgres_config import PostgresConfig
from utils.opensearch_utils import make_opensearch_document

logger = logging.getLogger(__name__)

BULK_MAX_ATTEMPTS = 3
BULK_RETRY_BASE_DELAY_SECONDS = 2

# <root>/src/planning/opensearch_sync.py -> <root>/config/opensearch_mapping.json (independent of the working directory)
MAPPING_PATH = Path(__file__).resolve().parents[2] / 'config' / 'opensearch_mapping.json'

# Keyset pagination: records.id is the primary key, so `id > last_id ORDER BY id LIMIT n` is an index range scan
# whose cost does not grow with the position in the table (in contrast to OFFSET).
_SELECT_BATCH = """
    SELECT r.id,
           r.record_identifier,
           r.url,
           r.datacite_json,
           r.embeddings,
           rep.code,
           e.harvest_url
    FROM records r
    JOIN endpoints e ON r.endpoint_id = e.id
    JOIN repositories rep ON r.repository_id = rep.id
    WHERE r.id > %s
    ORDER BY r.id
    LIMIT %s
"""

# Fields of old `datacite_json` values (old schema: id/doi) or old transforms that are not part of the documents anymore
LEGACY_FIELDS = ('id', 'doi', '_additional_metadata')


def _client() -> OpenSearch:
    opensearch_config = OpenSearchConfig()
    return OpenSearch(
        hosts=[{'host': opensearch_config.host, 'port': opensearch_config.port}],
        http_auth=None,
        use_ssl=False,
        # The default client timeout is 10 seconds, which is too short for some bulk requests.
        timeout=60,
        logger=logger,
    )


def create_index(index_name: str, embedding_dims: int) -> None:
    """Creates the index with the mapping of `config/opensearch_mapping.json`. Fails if the index already exists."""
    client = _client()
    try:
        if client.indices.exists(index=index_name):
            raise ValueError(f'Index {index_name} already exists in OpenSearch. Delete it or choose another name.')

        with open(MAPPING_PATH) as f:
            mapping = json.load(f)
        mapping['mappings']['properties']['emb']['dimension'] = embedding_dims

        client.indices.create(index=index_name, body=mapping)
        logger.info(f'Created index {index_name} (embedding dimension {embedding_dims})')
    finally:
        client.close()


def row_to_source(row: dict[str, Any]) -> dict[str, Any] | None:
    """OpenSearch document of a records row, same structure as in `transform_batch_impl` (reuse_embeddings).

    `url` is always taken from the records column: old `datacite_json` values may lack it (they have `id` and `doi`
    instead) and the column is what the transform uses for the `_id` of the document (and for deleting it).

    :return: the document, or None if the record has no `datacite_json` (nothing to index).
    """
    if row['datacite_json'] is None:
        return None

    source = {
        **make_opensearch_document(
            src=row['datacite_json'],
            repository=row['code'],
            harvest_url=row['harvest_url'],
            record_identifier=row['record_identifier'],
        ),
        'emb': row['embeddings'],
        'url': row['url'],
    }

    # old rows may still contain fields that the transform does not write anymore
    for field in LEGACY_FIELDS:
        source.pop(field, None)

    return source


def to_bulk_actions(sources: list[dict[str, Any]], index_name: str) -> list[dict[str, Any]]:
    """Bulk actions for OpenSearch, the same as `utils.embedding_utils.preprocess_batch` (the _id is the url).

    `row_to_source` always sets `url` from the records column, so it is present here.

    Not imported from there: that module imports fastembed, which only exists in the transform venv, not in the
    environment of this task.
    """
    return [{'_op_type': 'index', '_id': source['url'], '_index': index_name, '_source': source} for source in sources]


def _index_batch(client: OpenSearch, actions: list[dict[str, Any]]) -> int:
    """Index one deterministic batch, retrying transient transport failures.

    Document IDs are stable (the record URL), so replaying a batch after an ambiguous timeout
    safely overwrites the same documents instead of creating duplicates.
    """
    for attempt in range(1, BULK_MAX_ATTEMPTS + 1):
        try:
            success, _ = bulk(client, actions)
            return int(success)
        except OpenSearchConnectionError:
            if attempt == BULK_MAX_ATTEMPTS:
                raise
            delay = BULK_RETRY_BASE_DELAY_SECONDS * (2 ** (attempt - 1))
            logger.warning(
                'OpenSearch bulk request failed (attempt %s/%s); retrying in %s seconds',
                attempt,
                BULK_MAX_ATTEMPTS,
                delay,
                exc_info=True,
            )
            time.sleep(delay)

    raise RuntimeError('Unreachable bulk retry state')


def sync_records(
    index_name: str,
    batch_size: int,
    start_after_id: str = '',
    progress_callback: Callable[[str], None] | None = None,
) -> int:
    """Indexes all rows of the records table in OpenSearch, in batches of `batch_size` rows.

    The index must exist. Documents are indexed by id (the url), so running this again is harmless.

    :return: number of documents indexed.
    """
    if batch_size < 1:
        raise ValueError(f'batch_size must be >= 1, got {batch_size}')

    client = _client()
    indexed = 0
    skipped = 0
    last_id = start_after_id  # smaller than every id when starting from the beginning

    try:
        # autocommit: no transaction stays open during the whole (long) sync
        with psycopg.connect(
            **PostgresConfig().read_only_connection_params, row_factory=dict_row, autocommit=True
        ) as conn:
            while True:
                rows = conn.execute(_SELECT_BATCH, (last_id, batch_size)).fetchall()
                if not rows:
                    break
                last_id = rows[-1]['id']

                sources: list[dict[str, Any]] = []
                for row in rows:
                    source = row_to_source(row)
                    if source is None:
                        skipped += 1
                        logger.warning(f'Skipping record {row["id"]}: no datacite_json')
                    else:
                        sources.append(source)

                if sources:
                    # BulkIndexError for rejected documents still fails the task. Transport
                    # failures are retried by _index_batch with the same deterministic IDs.
                    indexed += _index_batch(client, to_bulk_actions(sources, index_name))

                # Save only after this page has been indexed (or skipped). If this write fails,
                # replaying the page is safe because its document IDs are deterministic.
                if progress_callback is not None:
                    progress_callback(last_id)

                logger.info(f'Synced up to record {last_id}: {indexed} documents indexed, {skipped} skipped')
    finally:
        client.close()

    return indexed
