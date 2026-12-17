-- Run by `create_db.py --db appdb` as the postgres admin (superuser), connected to appdb, on an empty schema public.
-- Creates the extensions and the 2 login roles of appdb with their privileges. Plain SQL, idempotent.
-- The tables are then created by the search_populate_appdb_dataset DAG, as the ingest role.
--
-- The roles are created without a password, so they cannot log in until the admin sets one:
--   ALTER ROLE appdb_ingest PASSWORD '...';  -- POSTGRES_APPDB_INGEST_PASSWORD
--   ALTER ROLE app PASSWORD '...';           -- POSTGRES_APPDB_SEARCH_PASSWORD
-- The role names are the defaults of POSTGRES_APPDB_INGEST_USER and POSTGRES_APPDB_SEARCH_USER.

-- Extensions of the search tables. The ingest role cannot create them
-- CASCADE also creates pgvector, required by vchord
CREATE EXTENSION IF NOT EXISTS vchord CASCADE;
CREATE EXTENSION IF NOT EXISTS pg_textsearch;
CREATE EXTENSION IF NOT EXISTS pg_trgm;
CREATE EXTENSION IF NOT EXISTS unaccent;

-- Login roles, when missing. Roles are shared by all the databases of the server
DO $$
BEGIN
    IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'appdb_ingest') THEN
        CREATE ROLE appdb_ingest LOGIN;
    END IF;
    IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'app') THEN
        CREATE ROLE app LOGIN;
    END IF;
END
$$;

-- Ingest role (search pipeline DAGs on airflow-worker): creates, so owns, the appdb tables
GRANT CONNECT ON DATABASE appdb TO appdb_ingest;
GRANT USAGE, CREATE ON SCHEMA public TO appdb_ingest;
-- Read only on the other warehouse databases (datasetdb, tooldb, filedb). Grants on their schemas cannot be
-- given from appdb, pg_read_all_data gives SELECT on the tables of all the databases of the server
GRANT pg_read_all_data TO appdb_ingest;

-- Search role (search-api): reads and writes the rows of the tables the ingest role creates,
-- only their owner can alter, truncate or drop them
GRANT CONNECT ON DATABASE appdb TO app;
GRANT USAGE ON SCHEMA public TO app;
ALTER DEFAULT PRIVILEGES FOR ROLE appdb_ingest IN SCHEMA public
    GRANT SELECT, INSERT, UPDATE, DELETE ON TABLES TO app;
ALTER DEFAULT PRIVILEGES FOR ROLE appdb_ingest IN SCHEMA public
    GRANT USAGE, SELECT ON SEQUENCES TO app;
