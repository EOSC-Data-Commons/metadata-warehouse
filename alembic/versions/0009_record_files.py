"""move record_files from the file DB to the dataset DB

The table is created empty, its rows are copied from the file DB by the DAG `warehouse_migrate_record_files`.
Compared to the file DB, `harvest_url` is replaced by `endpoint_id` (a foreign key to `endpoints`, as in `records`).
There is no foreign key to `records`: the file metadata and the records can be (re)computed independently of each
other, they are linked by (`endpoint_id`, `record_identifier`).

Revision ID: 0009_record_files
Revises: 0008_mddb_rest_v2
Create Date: 2026-12-09 12:00:00

"""

from typing import Sequence, Union

from alembic import op

# revision identifiers, used by Alembic.
revision: str = '0009_record_files'
down_revision: Union[str, Sequence[str], None] = '0008_mddb_rest_v2'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""

    # Enum types (moved from the file DB). ADLER-32 is included from the start.
    op.execute("CREATE TYPE file_identifier_type AS ENUM ('DOI', 'URL', 'URN', 'HANDLE', 'ARK')")
    op.execute("CREATE TYPE identifier_granularity_level AS ENUM ('Dataset')")
    op.execute("CREATE TYPE checksum_algorithm AS ENUM ('MD5', 'SHA-1', 'SHA-256', 'ADLER-32')")
    op.execute("COMMENT ON TYPE file_identifier_type IS 'Type of the identifier of a file'")
    op.execute(
        'COMMENT ON TYPE identifier_granularity_level IS '
        "'Granularity level of a file identifier; extend as new levels are encountered'"
    )
    op.execute("COMMENT ON TYPE checksum_algorithm IS 'Algorithm of the checksum of a file'")

    op.execute("""
        CREATE TABLE record_files (
            id UUID NOT NULL DEFAULT gen_random_uuid(),
            endpoint_id UUID NOT NULL,
            record_identifier TEXT NOT NULL,
            file_identifier TEXT NOT NULL,
            file_name TEXT NOT NULL,
            path TEXT,
            file_information_method TEXT,
            identifier_type file_identifier_type NOT NULL,
            identifier_granularity identifier_granularity_level NOT NULL DEFAULT 'Dataset',
            file_type TEXT,
            file_size BIGINT,
            checksum_type checksum_algorithm,
            checksum_value VARCHAR(128),
            file_version VARCHAR(50),
            download_url VARCHAR(2048) NOT NULL,
            downloadable BOOLEAN NOT NULL DEFAULT TRUE,
            file_created_at TIMESTAMP WITH TIME ZONE,
            file_last_modified_at TIMESTAMP WITH TIME ZONE,
            created_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT CURRENT_TIMESTAMP,
            updated_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT CURRENT_TIMESTAMP,
            CONSTRAINT record_files_pkey PRIMARY KEY (id),
            -- the leading columns (endpoint_id, record_identifier) also serve the lookups of the files of a record
            CONSTRAINT record_files_endpoint_id_record_identifier_file_identifier_key
                UNIQUE (endpoint_id, record_identifier, file_identifier),
            CONSTRAINT record_files_endpoint_id_fkey FOREIGN KEY (endpoint_id)
                REFERENCES endpoints(id) ON DELETE CASCADE,
            CONSTRAINT record_files_checksum_check CHECK (
                (checksum_type IS NULL AND checksum_value IS NULL) OR
                (checksum_type IS NOT NULL AND checksum_value IS NOT NULL)
            )
        )
    """)

    op.execute("COMMENT ON TABLE record_files IS 'File-level metadata for files linked to harvested records'")
    for column, comment in (
        ('id', 'Synthetic UUID primary key'),
        ('endpoint_id', 'References endpoints.id - the endpoint of the parent record'),
        (
            'record_identifier',
            'OAI-PMH identifier or unique record ID of the parent record (with endpoint_id: records.endpoint_id, '
            'records.record_identifier; no foreign key)',
        ),
        ('file_identifier', 'Source-assigned identifier for the file'),
        ('file_name', 'Name of the file'),
        ('path', 'Path of the file'),
        ('file_information_method', 'Method used to get file information'),
        ('identifier_type', 'Type of identifier for this file: DOI, URL, URN, etc.'),
        ('identifier_granularity', 'Granularity level of the identifier (e.g., Dataset)'),
        ('file_type', 'MIME type of the file (e.g., application/pdf)'),
        ('file_size', 'File size in bytes'),
        ('checksum_type', 'Algorithm used for checksum: MD5, SHA-1, SHA-256, ADLER-32'),
        ('checksum_value', 'Checksum hash value'),
        ('file_version', 'Version indicator for the file'),
        ('download_url', 'URL for downloading the file'),
        ('downloadable', 'Whether the file can be downloaded (TRUE) or is restricted (FALSE)'),
        ('file_created_at', 'Timestamp when the file was originally created at the source'),
        ('file_last_modified_at', 'Timestamp when the file was last modified at the source'),
        ('created_at', 'Timestamp when the row was created in the warehouse'),
        ('updated_at', 'Timestamp when the row was last updated in the warehouse'),
    ):
        op.execute(f"COMMENT ON COLUMN record_files.{column} IS '{comment}'")


def downgrade() -> None:
    """Downgrade schema. The rows of record_files are lost."""

    op.execute('DROP TABLE record_files')
    op.execute('DROP TYPE checksum_algorithm')
    op.execute('DROP TYPE identifier_granularity_level')
    op.execute('DROP TYPE file_identifier_type')
