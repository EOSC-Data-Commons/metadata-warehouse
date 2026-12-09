-- Run by `create_db.py --db appdb` as the postgres admin, connected to appdb.
-- Only the extensions are created here. The postgres admin must also create 2 login roles for appdb:
--
-- 1. Ingest role, used by the search pipeline DAGs on airflow-worker
--    POSTGRES_APPDB_INGEST_USER (default appdb_ingest) and POSTGRES_APPDB_INGEST_PASSWORD, in .env
--    - appdb: CONNECT, USAGE and CREATE on schema public (it creates and owns the tables)
--    - datasetdb: CONNECT, USAGE on schema public, SELECT on all tables (read only)
--
-- 2. Search role, used by search-api
--    POSTGRES_APPDB_SEARCH_USER (default app) and POSTGRES_APPDB_SEARCH_PASSWORD, in keys.env
--    - appdb: CONNECT, USAGE on schema public, SELECT/INSERT/UPDATE/DELETE on the tables of the ingest role
--      (default privileges FOR ROLE <ingest role>, the tables do not exist yet)
--
-- The tables are then created by the populate_appdb_dataset DAG, as the ingest role.

-- Extensions of the search tables. The ingest role cannot create them
-- CASCADE also creates pgvector, required by vchord
CREATE EXTENSION IF NOT EXISTS vchord CASCADE;
CREATE EXTENSION IF NOT EXISTS pg_textsearch;
CREATE EXTENSION IF NOT EXISTS pg_trgm;
CREATE EXTENSION IF NOT EXISTS unaccent;
