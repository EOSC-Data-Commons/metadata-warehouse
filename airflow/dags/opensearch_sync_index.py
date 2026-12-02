"""Fill a NEW OpenSearch index from the records table.

Use case: OpenSearch got out of sync with the database (e.g. records were deleted manually in the DB). Instead of
reindexing every harvest run (`warehouse_reindex_provider`), the records table is copied as it is:

    create_index  ->  plan_batches  ->  sync_batch (one mapped task per batch)  ->  summarize

* `create_index` creates the index (mapping from config/opensearch_mapping.json). If the index already exists the DAG
  run fails, nothing is changed.
* `plan_batches` splits the records table into id ranges of `batch_size` records. It returns only the ranges (first/last
  id), never the records.
* `sync_batch` reads the records of one range and bulk-indexes them. Nothing is calculated (embeddings and normalized
  metadata are stored in the table) and the table is not modified. Documents are indexed by id (the url), so a batch
  can be retried safely; a failed batch is retried without redoing the others.

If batches still fail after the retries, clear them in the Airflow UI to run them again (the index is kept, the
finished batches are not repeated). To start over, delete the index and trigger the DAG again.
"""

import os
from datetime import timedelta
from typing import Any

from airflow.sdk import Param, dag, get_current_context, task

DEFAULT_BATCH_SIZE = int(os.environ.get('CELERY_BATCH_SIZE', '250'))
# read when the DAG file is parsed; without it the parameter is required
DEFAULT_EMBEDDING_DIMS = {'default': int(os.environ['EMBEDDING_DIMS'])} if os.environ.get('EMBEDDING_DIMS') else {}


@dag(
    dag_id='warehouse_opensearch_sync_index',
    schedule=None,
    catchup=False,
    max_active_runs=1,
    tags=['warehouse'],
    params={
        'index_name': Param(
            type='string', minLength=1, description='Name of the NEW OpenSearch index (must not exist)'
        ),
        'batch_size': Param(DEFAULT_BATCH_SIZE, type='integer', minimum=1, description='Records per batch'),
        'embedding_dims': Param(
            **DEFAULT_EMBEDDING_DIMS,
            type='integer',
            minimum=1,
            description='Dimension of the embeddings (depends on EMBEDDING_MODEL)',
        ),
    },
)
def opensearch_sync_index() -> None:
    @task(retries=0)
    def create_index() -> None:
        from planning import opensearch_sync

        params = get_current_context()['params']
        opensearch_sync.create_index(params['index_name'], params['embedding_dims'])
        print(f'Created index {params["index_name"]}')

    @task(retries=0)
    def plan_batches() -> list[dict[str, Any]]:
        from planning import opensearch_sync

        params = get_current_context()['params']
        ranges = opensearch_sync.plan_batches(params['batch_size'])
        print(f'{sum(r.size for r in ranges)} records in {len(ranges)} batches')

        return [{**r._asdict(), 'index_name': params['index_name']} for r in ranges]

    # Retrying is safe: documents are indexed by id, so indexing a batch again overwrites the same documents.
    @task(retries=2, retry_delay=timedelta(minutes=1), execution_timeout=timedelta(hours=1))
    def sync_batch(batch: dict[str, Any]) -> int:
        from planning import opensearch_sync

        indexed = opensearch_sync.sync_batch(batch['index_name'], batch['first_id'], batch['last_id'])
        print(f'Indexed {indexed} of {batch["size"]} planned records ({batch["first_id"]} .. {batch["last_id"]})')
        return indexed

    @task
    def summarize(indexed: list[int]) -> None:
        print(f'Indexed {sum(indexed)} documents in {len(indexed)} batches')

    planned = plan_batches()
    results = sync_batch.expand(batch=planned)
    create_index() >> planned
    summarize(results)


opensearch_sync_index()
