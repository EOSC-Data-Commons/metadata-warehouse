import datetime
import json
import logging
import os
from pathlib import Path
from typing import Any

import psycopg
import xmltodict
from fastembed import TextEmbedding
from jsonschema.validators import validate
from lxml import etree as ET
from opensearchpy import OpenSearch
from opensearchpy.helpers import BulkIndexError, bulk
from psycopg.rows import dict_row

from config.opensearch_config import OpenSearchConfig
from config.postgres_config import PostgresConfig
from utils import handle_xml, normalize_datacite_json
from utils.embedding_utils import (
    OpenSearchSourceWithEmbedding,
    SourceWithEmbeddingText,
    add_embeddings_to_source,
    get_embedding_text_from_fields,
    preprocess_batch,
)
from utils.opensearch_utils import make_opensearch_document
from utils.queue_utils import HarvestEventQueue

# OAI-PMH XML namespaces
OAI_RECORD = f'{handle_xml.OAI}:record'
OAI_METADATA = f'{handle_xml.OAI}:metadata'

# Read from the environment when the module is imported; a missing value is reported when TransformResources is
# created, so importing this module does not fail in processes that do not transform anything.
EMBEDDING_MODEL = os.environ.get('EMBEDDING_MODEL', '')

# <root>/src/transform/transform_core.py -> <root>/config/schema.json (independent of the working directory)
SCHEMA_PATH = Path(__file__).resolve().parents[2] / 'config' / 'schema.json'

# default: ~/.cache/fastembed (/root/.cache/fastembed in the transform image, the airflow user's home in the Airflow image)
FASTEMBED_CACHE_DIR = os.environ.get('FASTEMBED_CACHE_DIR', str(Path.home() / '.cache' / 'fastembed'))

EMBED_API_KEY = os.environ.get('EMBED_API_KEY')
EMBED_API_URL = os.environ.get('EMBED_API_URL')

logger = logging.getLogger(__name__)


class TransformResources:
    """Everything a transform needs: embedding model, OpenSearch client, schema, DB config.

    Expensive to create (loads the embedding model): create it once per worker process or per task.
    """

    embedding_transformer: TextEmbedding
    client: OpenSearch
    schema: dict[Any, Any]
    postgres_config: PostgresConfig

    def __init__(self) -> None:
        if not EMBEDDING_MODEL:
            raise ValueError('Missing EMBEDDING_MODEL environment variable')

        self.embedding_transformer = TextEmbedding(model_name=EMBEDDING_MODEL, cache_dir=FASTEMBED_CACHE_DIR)
        logger.info(f'Setting up embedding transformer with model {EMBEDDING_MODEL}')

        opensearch_config = OpenSearchConfig()
        self.client = OpenSearch(
            hosts=[{'host': opensearch_config.host, 'port': opensearch_config.port}],
            http_auth=None,
            use_ssl=False,
            logger=logger,
        )

        self.postgres_config = PostgresConfig()

        with open(SCHEMA_PATH) as f:
            self.schema = json.load(f)


def transform_batch_impl(
    resources: TransformResources, batch: list[HarvestEventQueue], index_name: str, reuse_embeddings: bool
) -> int:
    """Transforms a batch of harvest events and writes them to OpenSearch and PostgreSQL.

    Independent of Airflow: called by the Airflow DAG `transform_index`.

    :return: number of documents successfully indexed in OpenSearch.
    """
    if not resources.client.indices.exists(index=index_name):
        raise ValueError(f'Index {index_name} does not exist in OpenSearch')

    # transform to JSON and normalize

    # Error handling: if an error is thrown, psycopg will roll back the whole transaction and the whole batch fails because the exception is re-raised,
    # making sure that only the whole batch is synced with PostgreSQL. See https://www.psycopg.org/psycopg3/docs/basic/transactions.html:
    # "Thankfully, if you use the connection context, Psycopg will commit the connection at the end of the block
    # (or roll it back if the block is exited with an exception)"
    # However, this is not true for OpenSearch since we use a different client to write or delete data in OpenSearch and this actions will take immediate effect.
    with psycopg.connect(**resources.postgres_config.connection_params, row_factory=dict_row) as conn:
        cur = conn.cursor()

        normalized: list[SourceWithEmbeddingText] = []
        for harvest_event in batch:
            if harvest_event.is_deleted:
                # find record in DB
                cur.execute(
                    """
                SELECT id, url FROM records
                WHERE endpoint_id = %s and record_identifier = %s
                """,
                    (harvest_event.endpoint_id, harvest_event.record_identifier),
                )

                record_to_delete = cur.fetchone()

                if record_to_delete is not None:
                    rec_id = record_to_delete['id']
                    # the OpenSearch _id is the url (see preprocess_batch), the doi column no longer exists
                    opensearch_id = record_to_delete['url']

                    try:
                        # delete document from OpenSearch
                        resources.client.delete(
                            index=index_name,
                            id=opensearch_id,
                            ignore=404,
                            # https://github.com/opensearch-project/opensearch-py/blob/4ef46e5c17234e3e9b09338c98a599e18d42f572/guides/document_lifecycle.md
                        )
                    except Exception as e:
                        logger.warning(f'Failed to delete {opensearch_id} from OpenSearch: {e}')
                        raise e

                    # delete record in DB
                    cur.execute(
                        """
                    DELETE FROM records WHERE id = %s;
                    """,
                        [rec_id],
                    )

                continue

            logger.debug(f'Processing {harvest_event}')

            # Catch and log errors
            try:
                normalized_record: Any
                if harvest_event.xml is None:
                    # JSON events are already normalized (DataCite JSON): nothing to convert, they are only validated.
                    # Note: values are kept as delivered. A JSON event may e.g. have types.resourceTypeGeneral
                    # 'dataset', whereas the XML path keeps what is written in the DataCite XML, usually 'Dataset'.
                    # In OpenSearch this field is a keyword (case-sensitive), so both spellings are distinct values.
                    normalized_record = harvest_event.json
                else:
                    root = ET.fromstring(harvest_event.xml.encode('utf-8'))
                    metadata_ns = handle_xml.detect_metadata_namespace(root)
                    payload_ns = handle_xml.detect_payload_namespace(root)
                    contents = handle_xml.preprocess_xml(root)

                    converted = xmltodict.parse(contents, process_namespaces=True)

                    if OAI_RECORD in converted and OAI_METADATA in converted[OAI_RECORD]:
                        metadata = converted[OAI_RECORD][OAI_METADATA]
                        result = handle_xml.get_resource(metadata, metadata_ns, payload_ns)

                        if result is None:
                            # Converted JSON cannot be processed, log this
                            logger.debug(
                                f'Cannot access resource element in {metadata} {harvest_event.record_identifier}'
                            )
                            continue

                        resource, metadata_namespace_for_access = result
                    else:
                        # Converted JSON cannot be processed, log this
                        logger.debug(f'Cannot access {OAI_METADATA} in: {converted}')
                        continue

                    logger.debug(contents)
                    logger.debug(metadata_ns)

                    normalized_record = normalize_datacite_json.normalize_datacite_json(
                        resource, metadata_namespace_for_access
                    )
                validate(instance=normalized_record, schema=resources.schema)
                normalized.append(
                    SourceWithEmbeddingText(
                        src=normalized_record,
                        textToEmbed=get_embedding_text_from_fields(normalized_record),
                        event=harvest_event,
                    )
                )

            except Exception as e:
                logger.info(
                    f'An error occurred for {harvest_event.record_identifier} in harvest_event {harvest_event.id} during transformation or validation: {e}'
                )

                cur.execute(
                    """
                    UPDATE harvest_events 
                    SET error_message = %s
                    WHERE id = %s  
                    """,
                    (str(e), harvest_event.id),
                )
                continue

        try:
            src_with_emb: list[OpenSearchSourceWithEmbedding] = []
            if reuse_embeddings:
                logger.info(f'Reusing embeddings from DB for {len(normalized)} records')
                for normalized_ele in normalized:
                    cur.execute(
                        """
                        SELECT embeddings FROM records
                        WHERE endpoint_id = %s AND record_identifier = %s
                        """,
                        (normalized_ele.event.endpoint_id, normalized_ele.event.record_identifier),
                    )
                    row = cur.fetchone()
                    if row is None:
                        raise ValueError(
                            f'No existing embeddings found for {normalized_ele.event.record_identifier} on endpoint {normalized_ele.event.endpoint_id}'
                        )
                    src_with_emb.append(
                        OpenSearchSourceWithEmbedding(
                            src={
                                **make_opensearch_document(
                                    src=normalized_ele.src,
                                    repository=normalized_ele.event.code,
                                    harvest_url=normalized_ele.event.harvest_url,
                                    record_identifier=normalized_ele.event.record_identifier,
                                ),
                                'emb': row['embeddings'],
                            },
                            harvest_event=normalized_ele.event,
                        )
                    )
            else:
                logger.info(f'About to Calculate embeddings for {len(normalized)}')
                src_with_emb = add_embeddings_to_source(
                    batch=normalized,
                    logger=logger,
                    embedding_model=resources.embedding_transformer,
                    api_key=EMBED_API_KEY,
                    base_url=EMBED_API_URL,
                    model_name=EMBEDDING_MODEL,
                )
                logger.info(f'Calculated embeddings for {len(src_with_emb)}')
            preprocessed = preprocess_batch([src_with_emb_ele.src for src_with_emb_ele in src_with_emb], index_name)
        except Exception as e:
            logger.error(f'Could not calculate embeddings: {e}')
            raise e

        try:
            success: int  # for success case only
            success, failed = bulk(resources.client, preprocessed)
            if success < len(src_with_emb):
                logger.error(
                    f'Normalized doc size was {len(src_with_emb)} but only {success} were imported into OpenSearch.'
                )

            opensearch_synced_at = datetime.datetime.now(datetime.timezone.utc).strftime('%Y-%m-%d %H:%M:%S.%f%z')
            logger.info(f'Bulk results: success {success} failed: {failed}')

            for rec in src_with_emb:
                # write to records table

                record_identifier = rec.harvest_event.record_identifier
                datestamp = rec.harvest_event.datestamp
                repository_id = rec.harvest_event.repository_id
                endpoint_id = rec.harvest_event.endpoint_id
                resource_type = 'Dataset'  # TODO: get this information from record
                title = rec.src['titles'][0]['title']
                xml = rec.harvest_event.xml
                json_metadata = json.dumps(rec.harvest_event.json) if xml is None else None
                metadata_format = 'XML' if xml is not None else 'JSON'
                protocol = 'OAI-PMH'
                url = rec.src.get('url')
                embeddings = rec.src['emb']
                datacite_json = json.dumps({**rec.src, 'emb': None})
                opensearch_synced = True
                additional_metadata = rec.harvest_event.additional_metadata

                # https://neon.com/postgresql/postgresql-tutorial/postgresql-upsert
                cur.execute(
                    """
                    INSERT INTO records 
                    (   
                        record_identifier,
                        repository_id,
                        endpoint_id,
                        resource_type,
                        title,
                        raw_metadata,
                        raw_metadata_json,
                        metadata_format,
                        metadata_protocol,
                        url,
                        embeddings,
                        embedding_model,
                        datacite_json,
                        opensearch_synced,
                        opensearch_synced_at,
                        additional_metadata,
                        datestamp
                    ) 
                    VALUES (
                        %s, %s, %s, %s, %s, XMLPARSE(DOCUMENT %s), %s::jsonb, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s
                    )
                    ON CONFLICT (endpoint_id, record_identifier)
                    DO UPDATE SET 
                        resource_type = EXCLUDED.resource_type,
                        title = EXCLUDED.title,
                        raw_metadata = EXCLUDED.raw_metadata,
                        raw_metadata_json = EXCLUDED.raw_metadata_json,
                        metadata_format = EXCLUDED.metadata_format,
                        url = EXCLUDED.url,
                        embeddings = EXCLUDED.embeddings,
                        embedding_model = EXCLUDED.embedding_model,
                        datacite_json = EXCLUDED.datacite_json,
                        opensearch_synced_at = EXCLUDED.opensearch_synced_at,
                        additional_metadata = EXCLUDED.additional_metadata,
                        datestamp = EXCLUDED.datestamp
                    """,
                    (
                        record_identifier,
                        repository_id,
                        endpoint_id,
                        resource_type,
                        title,
                        xml,
                        json_metadata,
                        metadata_format,
                        protocol,
                        url,
                        embeddings,
                        EMBEDDING_MODEL,
                        datacite_json,
                        opensearch_synced,
                        opensearch_synced_at,
                        additional_metadata,
                        datestamp,
                    ),
                )

                cur.execute(
                    """
                    UPDATE harvest_events 
                    SET error_message = NULL
                    WHERE id = %s  
                    """,
                    [rec.harvest_event.id],
                )

        except BulkIndexError as e:
            logger.error(f'OpenSearch bulk indexing failed: {e}')
            raise e
        except Exception as e:
            logger.error(f'Writing batch failed: {e}')
            raise e

    return success
