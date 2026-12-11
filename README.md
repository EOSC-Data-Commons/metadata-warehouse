# Metadata Warehouse

## Docker Compose Setup

This repo contains a `docker-compose.yml` file which configures the containers and their interaction.
To run the containers:
- users and passwords (adjust env variables as needed and set new passwords):
  ```sh
  cp env.template .env
  ```
  Optionally, add the following env variables for postgres and/or OpenSearch (not needed for local dev):
    - `POSTGRES_ADDRESS_DOCKER` (default "postgres", docker network internal) and `POSTGRES_PORT_DOCKER` (default 5432)
    - `POSTGRES_ADDRESS_HOST` (default "127.0.0.1", host) and `POSTGRES_PORT_HOST` (default 5432)
    - `OPENSEARCH_ADDRESS_DOCKER` (default "opensearch", docker network internal) and `OPENSEARCH_PORT_DOCKER` (default 9200)
    - `OPENSEARCH_ADDRESS_HOST` (default "127.0.0.1", host) and `OPENSEARCH_PORT_HOST` (default 9200)
    - `FASTAPI_ADDRESS` (default "127.0.0.1") and `FASTAPI_PORT` (default 8080)
- API keys for search API server:
  ```sh
  cp keys.env.template keys.env
  ```
- Dev config for docker containers:
  ```sh
  cp docker-compose.override.yml.template docker-compose.override.yml
  ```
- ```sh
  docker compose up -d
  ```
- create postgreSQL table structure, see below.
- create OpenSearch index, see below.
- run transformation process, see below.

## pgAdmin

- when using pgAdmin, register a new server with `Host name` "postgres" (container name in docker network) with port "5432".
- provide credentials as defined in `.env`.

# Basic Setup

- ```shell
  cd scripts
  ```
- Install [uv](https://docs.astral.sh/uv/) and run
  ```sh
  uv sync --frozen
  ```

## Prepare Data For Local Import

In production, the DB is populated by running the crawler. 
In development, it may be more convenient to load pre-harvested static data:
- create a folder per repository, e.g., `scripts/postgres_data/data/dans_arch`
- create an XML file containing records such as 
  ```xml 
  <Records xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance">
     <record xmlns="http://www.openarchives.org/OAI/2.0/">
     ...
     </record>
     ...
  </Records>
  ```
- fetch additional metadata using `scripts/postgres_data/dataverse.py` (Dataverse) or `scripts/postgres_data/get_meta.py` (HAL, Zenodo)
  Combine additional metadata files in one virtual structure using 
   
  Dataverse:
   ```python
    import json, glob
    
    lookup = {}
    for f in glob.glob('*.json'):
        with open(f) as fh:
            obj = json.load(fh)
        key = obj["data"]["datasetPersistentId"]
        lookup[key] = obj  # or just the fields you need
    
    # Optionally save it
    with open('lookup.json', 'w') as out:
        json.dump(lookup, out)
  ```

  HAL:
  ```python
  import json, glob
    
    lookup = {}
    for f in glob.glob('*.json'):
        with open(f) as fh:
            obj = json.load(fh)
        if len(obj["response"]["docs"]) == 1:
            key = obj["response"]["docs"][0]["halId_s"]
            lookup[key] = obj  # or just the fields you need
        else:
            print(f)
            print(obj)
    
    # Optionally save it
    with open('lookup.json', 'w') as out:
        json.dump(lookup, out)      
  ```
- check the settings in `scripts/postgres_data/import_data.py`:
  ```python
  HARVEST_ENDPOINTS = [
    ('DANS', 'https://archaeology.datastations.nl/oai', Path('data/dans_arch/dans_arch.xml'), Path('doi_dataverse/lookup.json'), None)
  ``` 
  where `data/dans_arch/dans_arch.xml` contains the OAI-PMH records and `doi_dataverse/lookup.json` the additional metadata.

## Create Postgres DB and Load and Transform Data

- ```sh
  cd scripts/postgres_data
  ```

- create table structure and repo config as defined in `scripts/postgres_data/create_sql/$dbname`
  ```sh
  uv run create_db.py --db $dbname [--reset]
  ```
  This will create and init the specified DB if it does not exist yet.
  If it already exists and should be **dropped and reinitialized**, 
  additionally provide the flag --reset. 

- the script defines the initial state of the database and should be stamped as the migration baseline.  
  **All further changes** to the database should be done as Alembic migrations.  
  To stamp the initial state as the baseline and then upgrade to the latest version:  
  ```sh
  # Alembic migrations are executed at project root
  cd ../..

  alembic stamp 0001_baseline  
  alembic upgrade head

  # Return to scripts
  cd scripts/postgres_data
  ```

- load XML data from `scripts/postgres_data/data` (populates table `harvest_events`):
  ```sh
   uv run import_data.py
  ```
  See [Prepare Data For Local Import](#Prepare-Data-For-Local-Import) for further details about local data preparation.

- transform data from `scripts/postgres_data/data` to a local dir
  (to test transformation, alternative to using the Celery process):
  ```sh
  uv run transform.py -i harvests_{repo_suffix} -o {repo_suffix}_json -s JSON_schema_file [-n] [-v]
  ```
  If the -n flag is provided, the JSON data will be normalized 
  (the raw JSON may look differently based on the input XML, see these [specs](https://www.xml.com/pub/a/2006/05/31/converting-between-xml-and-json.html)).
  If the -v flag is set, the JSON will be validated against the JSON schema file `utils/schema.json`

## Create OpenSearch Index

- ```sh
  cd scripts/opensearch_data
  ```

- create `test_datacite` index (deletes existing `test_datacite` index):

  ```sh
  uv run create_index.py
  ```

- for sample OpenSearch queries, see [open_search_queries](docs/open_search_queries.md)
- to test queries requiring vector embeddings, run
  ```sh
  uv run query_index.py
  ```

## Run Transformation Process

The transformer container provides an [API](http://127.0.0.1:8080/docs) to start the transformation and indexing process.

A transformation requires a `harvest_run_id`.
When running the script `import_data.py` (scripts/postgres_data/data),
for each endpoint a harves run is created, the single OAI-PMH records are registered as harvest events,
and the harvest run is then closed. Note that a transformation can only be performed for a closed harvest run.

- check if transformer container is up and running:
  ```sh
  http://127.0.0.1:8080/health
  ```

## Airflow

Airflow orchestrates the harvesting/transformation workflow (it replaces the custom scheduler step by step).
It runs with the CeleryExecutor: RabbitMQ (`broker`) is the Celery broker, and a dedicated Postgres
container (`airflow-postgres`) holds both Airflow's metadata and the Celery result backend.

Services: `airflow-api-server` (UI/API), `airflow-scheduler`, `airflow-dag-processor`, `airflow-worker`
(one-shot `airflow-init` migrates the DB and creates the admin user).

Setup (after `cp env.template .env`, see the `# Airflow` block there):
- set `AIRFLOW_FERNET_KEY`, `AIRFLOW_JWT_SECRET`, `AIRFLOW_API_SECRET_KEY` and change the default passwords
- on Linux set `AIRFLOW_UID` to the output of `id -u`
- ```sh
  docker compose build airflow-init   # builds the shared Airflow image once
  docker compose up -d
  ```
- UI: http://127.0.0.1:8081 (port from `docker-compose.override.yml`), login as `AIRFLOW_ADMIN_USER`
- DAG files live in `airflow/dags`. Unpause and trigger `hello_world` to smoke-test the setup
  (scheduler -> RabbitMQ -> worker -> warehouse API).

### DAG `transform_index`

Plans and runs the transformation of the harvest events of one closed harvest run (replaces `GET /index`).
Trigger it from the UI ("Trigger DAG w/ config") with:
- `harvest_run_id` (required), `index_name` (default `INDEX_NAME`), `reuse_embeddings`, `batch_size` (default `CELERY_BATCH_SIZE`)

`plan_batches` splits the run into batches; one mapped `run_batch` task per batch runs on `airflow-worker-transform`
(queue `transform`, one task at a time) in the transform venv of the Airflow image (`/opt/airflow/transform-venv`,
built from the repo's `uv.lock`). It loads the batch and runs `transform.transform_core.transform_batch_impl`,
the same logic as the legacy Celery task. `summarize` prints the totals. The log of each batch shows how long
loading the embedding model and the transformation took.

The embedding model cache `./cache/fastembed` is mounted into `airflow-worker-transform`, which runs as `AIRFLOW_UID`
(not root). If the model is not cached yet, make the directory writable first: `mkdir -p cache/fastembed && chmod -R a+rwX cache/fastembed`.

### DAG `harvest_and_index`

Replaces the custom scheduler: harvests the endpoints that are due and indexes the harvested runs.

1. `plan_endpoints` asks the API (`GET /harvest_run`) which endpoints are due (independent ones first, endpoints
   that depend on another endpoint, e.g. Zenodo after HAL, last)
2. `harvest_independent`, `harvest_dependent`: one mapped task per endpoint, one at a time. The crawler runs as a
   Python module (`harvester.run_harvest`) inside the Airflow worker, its logs are part of the task log.
   A failed endpoint fails only its own task, the others continue.
3. `plan_indexing` collects the runs closed since the DAG run started, `index_run` triggers `transform_index` for
   each of them (one after the other).

Params: `harvest_urls` (harvest only these endpoints), `all_runs` (index all closed runs), `index_name`,
`reuse_embeddings`, `batch_size`. Schedule: set `HARVEST_SCHEDULE` (cron) in `.env`, otherwise the DAG only runs
when triggered manually. The crawler version is set with `HARVESTER_REF` (branch/tag/commit, built into the image).

### DAG `check_file_sync`

Read-only check if the file metadata (`record_files`) can be looked up for the records (DAG id
`warehouse_check_file_sync`, manual trigger only). The file metadata of a record is found in `record_files` by the same
pair (`endpoint_id`, `record_identifier`) that identifies the record in `records`. There is no foreign key between the
two tables, so records and file metadata can be (re)computed independently of each other. For every endpoint the DAG
goes through its records and counts the matching rows in `record_files`. Nothing is written.

Trigger it from the UI ("Trigger DAG w/ config") with (all optional):
- `harvest_urls` (default: all endpoints)
- `only_possible_sync_issues` (default `false`): report only endpoints with possible sync issues
- `sample_size` (default 10): examples of possible sync issues per endpoint
- `batch_size` (default 1000): records per query
- `fail_on_possible_sync_issues` (default `false`): fail the DAG run if there are possible sync issues

The report in the log of the task `report` has per endpoint the number of records, the records with
`additional_metadata` (with its percentage of all records), the records with files, the file rows and the records per
bucket:
- `in_sync`: input for the file extractor (`additional_metadata`) and file rows
- `possible_sync_issue`: input and a supported provider, but no file rows (a signal, not a proof). The report also shows
  it as a percentage of the records with `additional_metadata` (not for SWISS, which does not use it)
- `expected_gap`: no `additional_metadata` and no file rows
- `unexpected_files`: file rows without `additional_metadata`
- `unsupported_provider`: `additional_metadata`, but the file extractor does not support the provider

SWISS is crawled from the web and does not use `additional_metadata`, so its records always count as having input.
The supported providers are a constant in `src/planning/file_sync_check.py`, keep it in sync with
`src/transform/file_meta_core.py`.

The check does not run on a consistent snapshot. The connection uses autocommit, so every batch is read on its own and
records and file rows can change while the DAG is running (for example by a harvest or a transform). This is on purpose:
a long-running transaction is not worth it for a report.

### DAG `migrate_record_files` (one-off)

`record_files` used to live in a separate database (`filedb`) and now is a table of the dataset DB (Alembic migration
`0009_record_files`, with `endpoint_id` instead of `harvest_url`). The DAG `warehouse_migrate_record_files` copies the
rows from the old file DB. Run it once, after the migration and while no `filemeta` indexing runs, then drop the old
file DB and delete the DAG:
- Only file rows of records that exist in the dataset DB (`endpoint_id`, `record_identifier`) are copied. Rows of a
  harvest url that has no endpoint, or of records that do not exist (anymore), are skipped and listed in the report
  (they can be recomputed by the `filemeta` indexing).
- The files of a record are copied all or nothing: a record that already has file rows in the dataset DB is skipped, so
  the DAG can be repeated.

Params: `source_db` (default `filedb`), `dry_run` (default `false`: only count), `batch_size` (default 500): records
per batch. The report is in the log of the task `report`. Afterwards the check DAG `warehouse_check_file_sync` shows
the coverage.

When a record is deleted by the transform, its rows in `record_files` are deleted as well.
A few `possible_sync_issue` records can therefore be transient. Run the DAG when no harvest or transform is running for
the endpoint, and run it again to confirm a result that looks wrong.

### DAG `opensearch_sync_index`

Fills a NEW OpenSearch index from the `records` table (DAG id `warehouse_opensearch_sync_index`). Use it when
OpenSearch is out of sync with the database, e.g. after records were deleted manually in the DB.
Unlike `reindex_provider` nothing is harvested, transformed or embedded: the stored `datacite_json` and `embeddings`
of every record are indexed, together with the repository code and harvest url of its endpoint.
Old records (from before the `doi` column was removed) are normalized like new ones: `url` is the `records.url` column,
which is also the document `_id`, and the legacy fields `id`, `doi` and `_additional_metadata` are not indexed.
The `records` table is only read.

Trigger it from the UI ("Trigger DAG w/ config") with:
- `index_name` (required, must NOT exist yet: if it exists the DAG run fails), `batch_size` (default `CELERY_BATCH_SIZE`),
  `embedding_dims` (default `EMBEDDING_DIMS`)

`create_index` creates the index with `config/opensearch_mapping.json`, `plan_batches` splits the table into ranges of
`records.id` (`batch_size` records each) and `sync_batch` bulk-indexes one range per mapped task. Batches are retried
twice (documents are indexed by id, so this is safe). If a batch still fails, clear it in the Airflow UI: finished
batches are not repeated. To start over, delete the index and trigger the DAG again.
The number of batches must not exceed `AIRFLOW__CORE__MAX_MAP_LENGTH` (10000 in `docker-compose.yml`): raise
`batch_size` for very large tables.

#### Environment variables

Optionally add the following env variables (not needed for local dev):

- `WAREHOUSE_API_URL` (default "http://transform:80")
- `INDEX_NAME` (default "test_datacite")

## Linting

To format all files properly, run:

- `uv run ruff format`
- `uv run ruff check --select I --fix`

## Run E2E Tests

Before running the e2e tests locally, set the env var `POSTGRES_DB` to `testdatasetdb`,
since the e2e tests and the API must use the same DB.

Note that the e2e tests reset `testdatasetdb` on each run. Because
the test DB name is hardcoded in the e2e tests, your production DB will not be
overwritten.

To run the e2e tests:
```sh
uv run pytest -s e2e
```

## Commit Message Conventions

Keep to this commit message [style](https://www.conventionalcommits.org/en/v1.0.0/#summary). 
For semantic versioning, see these [release-please](https://github.com/googleapis/release-please#how-should-i-write-my-commits).
Set up pre-commit hooks to check your messages before commiting them to the repo:
- `uv sync --frozen --all-extras --dev`
- `uv run pre-commit install --hook-type commit-msg`

See `.pre-commit-config.yaml` for further details.
