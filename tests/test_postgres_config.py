import unittest
from unittest.mock import patch

from config.postgres_config import PostgresConfig

ENV = {
    'POSTGRES_USER': 'user',
    'POSTGRES_PASSWORD': 'secret',
    'POSTGRES_DB': 'datasetdb',
    'POSTGRES_ADDRESS_DOCKER': 'db-host',
    'POSTGRES_PORT_DOCKER': '5433',
}


class TestPostgresConfig(unittest.TestCase):
    def test_read_only_connection_params(self):
        with patch.dict('os.environ', ENV, clear=True):
            config = PostgresConfig()

        read_only = config.read_only_connection_params

        self.assertEqual(read_only['options'], '-c default_transaction_read_only=on')
        # everything else is identical to the normal params, which stay unchanged
        self.assertEqual({k: v for k, v in read_only.items() if k != 'options'}, config.connection_params)
        self.assertNotIn('options', config.connection_params)

    def test_read_only_connection_params_for_other_db(self):
        with patch.dict('os.environ', ENV, clear=True):
            config = PostgresConfig(db='otherdb')

        self.assertEqual(config.read_only_connection_params['dbname'], 'otherdb')
