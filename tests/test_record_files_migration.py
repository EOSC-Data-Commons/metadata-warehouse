import unittest
from contextlib import contextmanager
from unittest.mock import patch

from src.planning import record_files_migration as rfm

ENDPOINT_ID = '11111111-1111-1111-1111-111111111111'
HARVEST_URL = 'https://example.org/oai'


def make_row(record_identifier, file_identifier, **overrides):
    row = {
        'id': f'id-{record_identifier}-{file_identifier}',
        'record_identifier': record_identifier,
        'file_identifier': file_identifier,
        'file_name': f'{file_identifier}.csv',
        'file_information_method': 'datahugger',
        'identifier_type': 'DOI',
        'identifier_granularity': 'Dataset',
        'file_type': 'text/csv',
        'file_size': 10,
        'checksum_type': None,
        'checksum_value': None,
        'file_version': None,
        'download_url': f'https://example.org/{file_identifier}',
        'file_created_at': None,
        'file_last_modified_at': None,
        'created_at': 'created',
        'updated_at': 'updated',
    }
    row.update(overrides)
    return row


def make_item(endpoint_id=ENDPOINT_ID, source_rows=3, dry_run=False, batch_size=2):
    return {
        'harvest_url': HARVEST_URL,
        'endpoint_id': endpoint_id,
        'source_rows': source_rows,
        'source_db': 'filedb',
        'batch_size': batch_size,
        'dry_run': dry_run,
    }


class FakeCursor:
    def __init__(self, rows=None, store=None):
        self.rows = rows or []
        self.store = store

    def fetchall(self):
        return self.rows

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def executemany(self, query, params):
        assert 'INSERT INTO record_files' in query
        self.store.extend(params)


class FakeDataset:
    """Dataset DB: the records that exist (record_identifier -> has file rows) and the inserted rows."""

    def __init__(self, records):
        self.records = records
        self.inserted = []
        self.transactions = 0

    def execute(self, query, params):
        assert 'FROM records' in query
        endpoint_id, identifiers = params
        assert endpoint_id == ENDPOINT_ID
        return FakeCursor(
            [
                {'record_identifier': identifier, 'has_files': self.records[identifier]}
                for identifier in identifiers
                if identifier in self.records
            ]
        )

    @contextmanager
    def transaction(self):
        self.transactions += 1
        yield

    def cursor(self):
        return FakeCursor(store=self.inserted)


class TestGroupByRecord(unittest.TestCase):
    def test_groups_keep_the_order(self):
        rows = [make_row('a', '1'), make_row('a', '2'), make_row('b', '1')]

        groups = rfm.group_by_record(rows)

        self.assertEqual(list(groups), ['a', 'b'])
        self.assertEqual([row['file_identifier'] for row in groups['a']], ['1', '2'])

    def test_no_rows(self):
        self.assertEqual(rfm.group_by_record([]), {})


class TestInsertValues(unittest.TestCase):
    def test_endpoint_id_is_the_second_value_and_matches_the_insert(self):
        values = rfm.insert_values(ENDPOINT_ID, make_row('a', '1'))

        self.assertEqual(values[0], 'id-a-1')
        self.assertEqual(values[1], ENDPOINT_ID)
        self.assertEqual(values[2], 'a')
        # one value per column of the file DB plus endpoint_id, one placeholder for each of them
        self.assertEqual(len(values), len(rfm.COLUMNS) + 1)
        self.assertEqual(rfm._INSERT.count('%s'), len(values))


class TestCopyBatch(unittest.TestCase):
    def test_copies_only_existing_records_without_files(self):
        dataset = FakeDataset({'new': False, 'has-files': True})  # 'gone' does not exist
        rows = [
            make_row('gone', '1'),
            make_row('has-files', '1'),
            make_row('new', '1'),
            make_row('new', '2'),
        ]
        stats = rfm.new_stats(make_item())

        rfm.copy_batch(dataset, ENDPOINT_ID, rows, stats, dry_run=False)

        self.assertEqual([values[2:4] for values in dataset.inserted], [('new', '1'), ('new', '2')])
        self.assertTrue(all(values[1] == ENDPOINT_ID for values in dataset.inserted))
        self.assertEqual(dataset.transactions, 1)
        self.assertEqual(stats['records'], 3)
        self.assertEqual((stats['records_copied'], stats['rows_copied']), (1, 2))
        self.assertEqual((stats['records_without_record'], stats['rows_without_record']), (1, 1))
        self.assertEqual((stats['records_already_present'], stats['rows_already_present']), (1, 1))

    def test_dry_run_writes_nothing_but_counts(self):
        dataset = FakeDataset({'new': False})
        stats = rfm.new_stats(make_item(dry_run=True))

        rfm.copy_batch(dataset, ENDPOINT_ID, [make_row('new', '1')], stats, dry_run=True)

        self.assertEqual(dataset.inserted, [])
        self.assertEqual(dataset.transactions, 0)
        self.assertEqual(stats['rows_copied'], 1)

    def test_nothing_to_copy_opens_no_transaction(self):
        dataset = FakeDataset({'has-files': True})
        stats = rfm.new_stats(make_item())

        rfm.copy_batch(dataset, ENDPOINT_ID, [make_row('has-files', '1')], stats, dry_run=False)

        self.assertEqual(dataset.transactions, 0)
        self.assertEqual(dataset.inserted, [])


class FakeSource:
    """File DB: answers the keyset query with whole records, `limit` records per batch."""

    def __init__(self, rows):
        self.rows = rows
        self.after = []

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def execute(self, query, params):
        assert 'FROM record_files' in query
        assert params['harvest_url'] == HARVEST_URL
        self.after.append(params['after'])
        remaining = {row['record_identifier'] for row in self.rows if row['record_identifier'] > params['after']}
        identifiers = sorted(remaining)
        wanted = set(identifiers[: params['limit']])
        return FakeCursor([row for row in self.rows if row['record_identifier'] in wanted])


class FakeDatasetConnection(FakeDataset):
    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False


class TestCopyEndpoint(unittest.TestCase):
    def test_batches_cover_all_records_and_never_split_a_record(self):
        source = FakeSource(
            [make_row('a', '1'), make_row('a', '2'), make_row('b', '1'), make_row('c', '1'), make_row('c', '2')]
        )
        dataset = FakeDatasetConnection({'a': False, 'b': True, 'c': False})

        with (
            patch.object(rfm.psycopg, 'connect', side_effect=[source, dataset]),
            patch.object(rfm, 'PostgresConfig'),
        ):
            stats = rfm.copy_endpoint(make_item(source_rows=5, batch_size=2))

        # 3 records in batches of 2 records: a+b, c, and a fourth query that ends the loop
        self.assertEqual(source.after, ['', 'b', 'c'])
        self.assertEqual(stats['records'], 3)
        self.assertEqual((stats['records_copied'], stats['rows_copied']), (2, 4))
        self.assertEqual((stats['records_already_present'], stats['rows_already_present']), (1, 1))
        self.assertEqual(sorted(values[3] for values in dataset.inserted), ['1', '1', '2', '2'])

    def test_harvest_url_without_endpoint_is_reported_and_not_copied(self):
        with patch.object(rfm.psycopg, 'connect', side_effect=AssertionError('no connection needed')):
            stats = rfm.copy_endpoint(make_item(endpoint_id=None, source_rows=7))

        self.assertFalse(stats['endpoint_found'])
        self.assertEqual(stats['rows_without_endpoint'], 7)
        self.assertEqual(stats['rows_copied'], 0)


class TestReport(unittest.TestCase):
    def make_results(self):
        copied = rfm.new_stats(make_item(source_rows=4))
        copied.update(records=3, records_copied=2, rows_copied=3, records_without_record=1, rows_without_record=1)

        other = make_item(endpoint_id=None, source_rows=5)
        other['harvest_url'] = 'https://old.example.org/api'
        unmapped = rfm.new_stats(other)
        unmapped['rows_without_endpoint'] = 5

        return [copied, unmapped]

    def test_report_has_all_harvest_urls_and_the_total(self):
        report = rfm.format_report(self.make_results(), dry_run=False)

        self.assertIn(f'{HARVEST_URL}\n', report)
        self.assertIn('copied: 2 records, 3 rows', report)
        self.assertIn('NO ENDPOINT with this harvest url: 5 rows not copied', report)
        self.assertIn(
            'TOTAL (2 harvest urls): source rows: 9, copied: 3 rows (2 records), '
            'record does not exist: 1 rows, record already has files: 0 rows, no endpoint: 5 rows',
            report,
        )
        self.assertIn('Harvest urls without endpoint (1): https://old.example.org/api', report)
        self.assertNotIn('DRY RUN', report)

    def test_dry_run_is_marked(self):
        report = rfm.format_report(self.make_results(), dry_run=True)

        self.assertIn('TOTAL (DRY RUN, nothing was written) (2 harvest urls)', report)

    def test_empty_file_db(self):
        report = rfm.format_report([], dry_run=False)

        self.assertIn('The file DB has no record_files rows', report)
        self.assertIn('TOTAL (0 harvest urls)', report)
        self.assertNotIn('without endpoint (', report)


if __name__ == '__main__':
    unittest.main()
