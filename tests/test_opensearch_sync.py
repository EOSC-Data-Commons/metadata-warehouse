import copy
import unittest
from unittest.mock import patch

from src.planning import opensearch_sync
from src.planning.batching import BatchRange


def make_row(n, datacite_json='default'):
    if datacite_json == 'default':
        datacite_json = {'url': f'https://example.org/{n}', 'emb': None}
    return {
        'id': f'id-{n}',
        'record_identifier': f'oai:example:{n}',
        'url': f'https://example.org/{n}',
        'datacite_json': datacite_json,
        'embeddings': [0.1 * n, 0.2 * n],
        'code': 'REPO',
        'harvest_url': 'https://example.org/oai',
    }


class TestRowToSource(unittest.TestCase):
    def test_structure(self):
        self.assertEqual(
            opensearch_sync.row_to_source(make_row(1)),
            {
                'url': 'https://example.org/1',
                'emb': [0.1, 0.2],
                '_repo': 'REPO',
                '_harvest_url': 'https://example.org/oai',
                '_record_identifier': 'oai:example:1',
            },
        )

    def test_embeddings_column_replaces_emb_of_json(self):
        row = make_row(1)
        row['datacite_json']['emb'] = [9.9]
        self.assertEqual(opensearch_sync.row_to_source(row)['emb'], [0.1, 0.2])

    def test_without_datacite_json(self):
        self.assertIsNone(opensearch_sync.row_to_source(make_row(1, datacite_json=None)))

    def test_old_record_is_normalized(self):
        # old schema: no url, but id and doi (and the field of an old transform)
        old_json = {
            'id': 'https://doi.org/10.1234/abc',
            'doi': '10.1234/abc',
            '_additional_metadata': {'a': 1},
            'emb': None,
            'titles': [{'title': 'A title'}],
        }

        source = opensearch_sync.row_to_source(make_row(1, datacite_json=old_json))

        self.assertEqual(
            source,
            {
                'url': 'https://example.org/1',
                'titles': [{'title': 'A title'}],
                'emb': [0.1, 0.2],
                '_repo': 'REPO',
                '_harvest_url': 'https://example.org/oai',
                '_record_identifier': 'oai:example:1',
            },
        )

    def test_url_column_wins(self):
        row = make_row(1, datacite_json={'url': 'https://other.example.org/x', 'emb': None})
        self.assertEqual(opensearch_sync.row_to_source(row)['url'], 'https://example.org/1')

    def test_row_is_not_modified(self):
        row = make_row(1, datacite_json={'id': 'x', 'doi': 'y', 'emb': None})
        expected = copy.deepcopy(row)

        opensearch_sync.row_to_source(row)

        self.assertEqual(row, expected)


class TestToBulkActions(unittest.TestCase):
    def test_action_structure(self):
        source = {'url': 'https://example.org/1', 'titles': []}
        self.assertEqual(
            opensearch_sync.to_bulk_actions([source], 'idx'),
            [{'_op_type': 'index', '_id': 'https://example.org/1', '_index': 'idx', '_source': source}],
        )


class TestCreateIndex(unittest.TestCase):
    @patch('src.planning.opensearch_sync._client')
    def test_aborts_if_index_exists(self, client_factory):
        client = client_factory.return_value
        client.indices.exists.return_value = True

        with self.assertRaises(ValueError):
            opensearch_sync.create_index('idx', 384)

        client.indices.create.assert_not_called()
        client.close.assert_called_once()

    @patch('src.planning.opensearch_sync._client')
    def test_creates_index_with_dimension(self, client_factory):
        client = client_factory.return_value
        client.indices.exists.return_value = False

        opensearch_sync.create_index('idx', 384)

        client.indices.create.assert_called_once()
        kwargs = client.indices.create.call_args.kwargs
        self.assertEqual(kwargs['index'], 'idx')
        self.assertEqual(kwargs['body']['mappings']['properties']['emb']['dimension'], 384)
        client.close.assert_called_once()


class TestPlanBatches(unittest.TestCase):
    @patch('src.planning.opensearch_sync.PostgresConfig')
    @patch('src.planning.opensearch_sync.psycopg.connect')
    def test_keyset_ranges(self, connect, _postgres_config):
        # 5 ids, batch size 2 -> 3 ranges; an empty page (size 0) ends the loop
        conn = connect.return_value.__enter__.return_value
        conn.execute.return_value.fetchone.side_effect = [
            {'first_id': 'id-1', 'last_id': 'id-2', 'size': 2},
            {'first_id': 'id-3', 'last_id': 'id-4', 'size': 2},
            {'first_id': 'id-5', 'last_id': 'id-5', 'size': 1},
            {'first_id': None, 'last_id': None, 'size': 0},
        ]

        self.assertEqual(
            opensearch_sync.plan_batches(2),
            [BatchRange('id-1', 'id-2', 2), BatchRange('id-3', 'id-4', 2), BatchRange('id-5', 'id-5', 1)],
        )
        # every query continues after the last id of the previous range
        self.assertEqual(
            [call.args[1] for call in conn.execute.call_args_list],
            [('', 2), ('id-2', 2), ('id-4', 2), ('id-5', 2)],
        )

    @patch('src.planning.opensearch_sync.PostgresConfig')
    @patch('src.planning.opensearch_sync.psycopg.connect')
    def test_empty_table(self, connect, _postgres_config):
        conn = connect.return_value.__enter__.return_value
        conn.execute.return_value.fetchone.return_value = {'first_id': None, 'last_id': None, 'size': 0}

        self.assertEqual(opensearch_sync.plan_batches(2), [])

    def test_invalid_batch_size(self):
        with self.assertRaises(ValueError):
            opensearch_sync.plan_batches(0)


class TestSyncBatch(unittest.TestCase):
    @patch('src.planning.opensearch_sync.PostgresConfig')
    @patch('src.planning.opensearch_sync.bulk')
    @patch('src.planning.opensearch_sync.psycopg.connect')
    @patch('src.planning.opensearch_sync._client')
    def test_reads_range_and_indexes(self, _client, connect, bulk, _postgres_config):
        conn = connect.return_value.__enter__.return_value
        conn.execute.return_value.fetchall.return_value = [
            make_row(1),
            make_row(2, datacite_json=None),
            make_row(3, datacite_json={'id': 'https://doi.org/10.1/x', 'doi': '10.1/x'}),
        ]
        bulk.side_effect = lambda client, actions: (len(list(actions)), [])

        indexed = opensearch_sync.sync_batch('idx', 'id-1', 'id-3')

        self.assertEqual(indexed, 2)
        self.assertEqual(conn.execute.call_args.args[1], ('id-1', 'id-3'))
        actions = bulk.call_args.args[1]
        self.assertEqual([a['_id'] for a in actions], ['https://example.org/1', 'https://example.org/3'])
        self.assertEqual(actions[0]['_index'], 'idx')
        self.assertNotIn('doi', actions[1]['_source'])
        _client.return_value.close.assert_called_once()

    @patch('src.planning.opensearch_sync.PostgresConfig')
    @patch('src.planning.opensearch_sync.bulk')
    @patch('src.planning.opensearch_sync.psycopg.connect')
    @patch('src.planning.opensearch_sync._client')
    def test_empty_range_indexes_nothing(self, _client, connect, bulk, _postgres_config):
        connect.return_value.__enter__.return_value.execute.return_value.fetchall.return_value = []

        self.assertEqual(opensearch_sync.sync_batch('idx', 'a', 'b'), 0)

        bulk.assert_not_called()
        _client.return_value.close.assert_called_once()


if __name__ == '__main__':
    unittest.main()
