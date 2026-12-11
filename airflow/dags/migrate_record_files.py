"""One-off: copy `record_files` from the (old) file DB to the dataset DB. Trigger manually, once.

    plan_endpoints  ->  copy_endpoint (one mapped task per harvest url of the file DB)  ->  report

Run it after the Alembic migration `0009_record_files` (which creates the empty table in the dataset DB) and while no
`filemeta` indexing runs. The file DB identifies the endpoint of a file by its harvest url, the dataset DB by
`endpoint_id`. Only rows of existing endpoints and existing records are copied, and only for records that have no
file rows in the dataset DB yet, so it is safe to run the DAG again. Use `dry_run` to see the counts first. The details
are described in `planning/record_files_migration.py`, the result is written to the log of the task `report`.

When the report is fine, drop the file DB and delete this DAG.
"""

import os
from datetime import timedelta
from typing import Any

from airflow.sdk import Param, dag, get_current_context, task

DEFAULT_BATCH_SIZE = int(os.environ.get('MIGRATE_BATCH_SIZE', '500'))


@dag(
    dag_id='warehouse_migrate_record_files',
    schedule=None,
    catchup=False,
    max_active_runs=1,
    tags=['warehouse'],
    params={
        'source_db': Param('filedb', type='string', minLength=1, description='Name of the file DB to copy from'),
        'dry_run': Param(False, type='boolean', description='Only count, do not write anything'),
        'batch_size': Param(DEFAULT_BATCH_SIZE, type='integer', minimum=1, description='Records per batch'),
    },
)
def migrate_record_files() -> None:
    @task(retries=0)
    def plan_endpoints() -> list[dict[str, Any]]:
        from planning.record_files_migration import list_endpoints

        params = get_current_context()['params']

        items = list_endpoints(params['source_db'], params['batch_size'], params['dry_run'])
        print(f'{len(items)} harvest urls in the file DB')

        return items

    # A batch is written in one transaction and records that already have file rows are skipped, so retrying is safe.
    @task(retries=2, retry_delay=timedelta(minutes=1), execution_timeout=timedelta(hours=6))
    def copy_endpoint(item: dict[str, Any]) -> dict[str, Any]:
        from planning.record_files_migration import copy_endpoint as copy

        return copy(item)

    @task(retries=0)
    def report(results: list[dict[str, Any]]) -> None:
        from planning.record_files_migration import format_report

        params = get_current_context()['params']

        print(format_report(list(results), params['dry_run']))

    report(copy_endpoint.expand(item=plan_endpoints()))


migrate_record_files()
