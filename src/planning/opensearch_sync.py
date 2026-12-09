"""Sync the `records` table to a new OpenSearch index (used by the Airflow DAG `warehouse_opensearch_sync_index`).

Nothing is calculated here: `records.datacite_json` already holds the normalized document and `records.embeddings` the
embedding, which is exactly what the transform wrote to OpenSearch. The repository code and the harvest url are
read from the repository and the endpoint of the record. The table is only read, never written.

The table is first split into id ranges (`plan_batches`, tiny result); every range is then indexed by its own Airflow
task (`sync_batch`), so a failed batch can be retried without redoing the others.

Old records (written before the doi column was removed) are normalized to the structure of the current transform:
`url` is the `records.url` column (which is also the document `_id`) and the legacy fields are removed.
"""

import json
import logging
from pathlib import Path
from typing import Any

import psycopg
from opensearchpy import OpenSearch
from opensearchpy.helpers import bulk
from psycopg.rows import dict_row

from config.opensearch_config import OpenSearchConfig
from config.postgres_config import PostgresConfig
from planning.batching import BatchRange
from utils.opensearch_utils import make_opensearch_document

logger = logging.getLogger(__name__)

# <root>/src/planning/opensearch_sync.py -> <root>/config/opensearch_mapping.json (independent of the working directory)
MAPPING_PATH = Path(__file__).resolve().parents[2] / 'config' / 'opensearch_mapping.json'

# Keyset pagination for the planning: `id > last_id ORDER BY id LIMIT n` is an index-only range scan of n entries, whose
# cost does not grow with the position in the table (in contrast to OFFSET). One query returns one whole batch range.
_SELECT_RANGE = """
    SELECT min(id) AS first_id, max(id) AS last_id, count(*) AS size
    FROM (SELECT id FROM records WHERE id > %s ORDER BY id LIMIT %s) page
"""

# A planned batch is a range of records.id (primary key, ordered): `id BETWEEN first AND last` is an index range scan.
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
    WHERE r.id BETWEEN %s AND %s
    ORDER BY r.id
"""

# Fields of old `datacite_json` values (old schema: id/doi) or old transforms that are not part of the documents anymore
LEGACY_FIELDS = ('id', 'doi', '_additional_metadata')


def _client() -> OpenSearch:
    opensearch_config = OpenSearchConfig()
    return OpenSearch(
        hosts=[{'host': opensearch_config.host, 'port': opensearch_config.port}],
        http_auth=None,
        use_ssl=False,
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


def plan_batches(batch_size: int) -> list[BatchRange]:
    """Splits the records table into consecutive id ranges of `batch_size` records (the last one may be smaller).

    Keyset pagination over `records.id`: one small query per batch, the ids themselves are never transferred.
    The result is tiny and can be passed around as an Airflow XCom.
    """
    if batch_size < 1:
        raise ValueError(f'batch_size must be >= 1, got {batch_size}')

    ranges: list[BatchRange] = []
    last_id = ''  # smaller than every id

    # autocommit: no transaction stays open while planning
    with psycopg.connect(**PostgresConfig().read_only_connection_params, row_factory=dict_row, autocommit=True) as conn:
        while True:
            page = conn.execute(_SELECT_RANGE, (last_id, batch_size)).fetchone()
            if page is None or page['size'] == 0:
                break
            ranges.append(BatchRange(first_id=str(page['first_id']), last_id=str(page['last_id']), size=page['size']))
            last_id = page['last_id']

    return ranges


def sync_batch(index_name: str, first_id: str, last_id: str) -> int:
    """Indexes the records with id in [first_id, last_id] in OpenSearch.

    The index must exist. Documents are indexed by id (the url), so running a batch again (retry) is harmless.
    Records that were deleted since the planning are simply not found, new ones inside the range are indexed too.

    :return: number of documents indexed.
    """
    client = _client()
    try:
        # autocommit: no transaction stays open
        with psycopg.connect(
            **PostgresConfig().read_only_connection_params, row_factory=dict_row, autocommit=True
        ) as conn:
            rows = conn.execute(_SELECT_BATCH, (first_id, last_id)).fetchall()

        sources: list[dict[str, Any]] = []
        skipped = 0
        for row in rows:
            source = row_to_source(row)
            if source is None:
                skipped += 1
                logger.warning(f'Skipping record {row["id"]}: no datacite_json')
            else:
                sources.append(source)

        indexed = 0
        if sources:
            # raises BulkIndexError if documents are rejected, which fails the task (and triggers a retry)
            indexed, _ = bulk(client, to_bulk_actions(sources, index_name))

        logger.info(f'Synced records {first_id} .. {last_id}: {indexed} documents indexed, {skipped} skipped')
    finally:
        client.close()

    return indexed
