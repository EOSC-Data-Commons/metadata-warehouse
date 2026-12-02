import unittest
from unittest.mock import patch

from src.planning import file_sync_check as fsc


def make_endpoint(code='ZENODO', supported=True, uses_additional_metadata=True):
    return {
        'endpoint_id': 'endpoint-1',
        'harvest_url': 'https://example.org/oai',
        'code': code,
        'supported': supported,
        'uses_additional_metadata': uses_additional_metadata,
    }


class TestExtractorSupport(unittest.TestCase):
    def test_swiss_does_not_use_additional_metadata(self):
        self.assertEqual(fsc.extractor_support('SWISS', None), (True, False))

    def test_supported_codes(self):
        for code in fsc.EXTRACTOR_CODES:
            self.assertEqual(fsc.extractor_support(code, {}), (True, True), code)

    def test_unsupported_code(self):
        self.assertEqual(fsc.extractor_support('PANOSC', {}), (False, True))

    def test_dataverse_is_found_by_additional_metadata_params(self):
        params = {'additional_metadata_params': {'endpoint': 'https://dv/api', 'protocol': 'DATAVERSE_API'}}
        self.assertEqual(fsc.extractor_support('DANS', params), (True, True))

    def test_dataverse_needs_endpoint_and_protocol(self):
        self.assertEqual(
            fsc.extractor_support('DANS', {'additional_metadata_params': {'protocol': 'DATAVERSE_API'}}), (False, True)
        )
        self.assertEqual(
            fsc.extractor_support('DANS', {'additional_metadata_params': {'endpoint': 'https://dv/api'}}), (False, True)
        )


class TestClassifyRecord(unittest.TestCase):
    def test_buckets(self):
        cases = [
            # has_additional_metadata, has_files, supported, uses_additional_metadata, bucket
            (True, True, True, True, fsc.IN_SYNC),
            (True, False, True, True, fsc.POSSIBLE_SYNC_ISSUE),
            (False, False, True, True, fsc.EXPECTED_GAP),
            (False, True, True, True, fsc.UNEXPECTED_FILES),
            (True, False, False, True, fsc.UNSUPPORTED_PROVIDER),
            (True, True, False, True, fsc.IN_SYNC),
            (False, False, False, True, fsc.EXPECTED_GAP),
        ]
        for *args, bucket in cases:
            self.assertEqual(fsc.classify_record(*args), bucket, args)

    def test_swiss_has_always_input(self):
        self.assertEqual(fsc.classify_record(False, True, True, False), fsc.IN_SYNC)
        self.assertEqual(fsc.classify_record(False, False, True, False), fsc.POSSIBLE_SYNC_ISSUE)


class TestUpdateStats(unittest.TestCase):
    def test_counts_and_samples(self):
        endpoint = make_endpoint()
        stats = fsc.new_stats(endpoint)
        records = [
            {'record_identifier': 'a', 'has_additional_metadata': True},  # 2 files
            {'record_identifier': 'b', 'has_additional_metadata': True},  # no files: possible sync issue
            {'record_identifier': 'c', 'has_additional_metadata': True},  # no files: possible sync issue
            {'record_identifier': 'd', 'has_additional_metadata': False},  # expected gap
            {'record_identifier': 'e', 'has_additional_metadata': False},  # unexpected files
        ]

        fsc.update_stats(stats, endpoint, records, {'a': 2, 'e': 1}, sample_size=1)

        self.assertEqual(stats['records'], 5)
        self.assertEqual(stats['with_additional_metadata'], 3)
        self.assertEqual(stats['records_with_files'], 2)
        self.assertEqual(stats['file_rows'], 3)
        self.assertEqual(
            {bucket: stats[bucket] for bucket in fsc.BUCKETS},
            {
                fsc.IN_SYNC: 1,
                fsc.POSSIBLE_SYNC_ISSUE: 2,
                fsc.EXPECTED_GAP: 1,
                fsc.UNEXPECTED_FILES: 1,
                fsc.UNSUPPORTED_PROVIDER: 0,
            },
        )
        self.assertEqual(stats['samples'], ['b'])
        self.assertTrue(fsc.has_possible_sync_issues(stats))

    def test_sample_size_zero(self):
        endpoint = make_endpoint()
        stats = fsc.new_stats(endpoint)
        fsc.update_stats(stats, endpoint, [{'record_identifier': 'a', 'has_additional_metadata': True}], {}, 0)
        self.assertEqual(stats['samples'], [])
        self.assertEqual(stats[fsc.POSSIBLE_SYNC_ISSUE], 1)


class FakeCursor:
    def __init__(self, rows):
        self.rows = rows

    def fetchall(self):
        return self.rows


class FakeConnection:
    """Answers the three queries of check_endpoint from in-memory data."""

    def __init__(self, records=None, files=None):
        self.records = records or []  # (record_identifier, has_additional_metadata), sorted
        self.files = files or {}  # record_identifier -> number of file rows
        self.record_queries = []

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def execute(self, query, params):
        if 'FROM records' in query:
            _, last_identifier, limit = params
            self.record_queries.append(last_identifier)
            rows = [
                {'record_identifier': identifier, 'has_additional_metadata': has_additional}
                for identifier, has_additional in self.records
                if identifier > last_identifier
            ]
            return FakeCursor(rows[:limit])

        harvest_url, identifiers = params
        self.assert_file_lookup(harvest_url)
        return FakeCursor(
            [{'record_identifier': i, 'files': self.files[i]} for i in identifiers if self.files.get(i, 0) > 0]
        )

    def assert_file_lookup(self, harvest_url):
        assert harvest_url == 'https://example.org/oai'


class TestCheckEndpoint(unittest.TestCase):
    def test_batches_cover_all_records(self):
        records = [(f'id-{n}', n % 2 == 0) for n in range(5)]
        datasets = FakeConnection(records=records)
        files = FakeConnection(files={'id-0': 3, 'id-1': 1})

        with (
            patch.object(fsc.psycopg, 'connect', side_effect=[datasets, files]),
            patch.object(fsc, 'PostgresConfig'),
            patch.object(fsc, 'file_db_config'),
        ):
            stats = fsc.check_endpoint(make_endpoint(), batch_size=2, sample_size=10)

        # 5 records in batches of 2: three queries with data and a fourth that ends the loop
        self.assertEqual(datasets.record_queries, ['', 'id-1', 'id-3', 'id-4'])
        self.assertEqual(stats['records'], 5)
        self.assertEqual(stats['records_with_files'], 2)
        self.assertEqual(stats['file_rows'], 4)
        self.assertEqual(stats[fsc.IN_SYNC], 1)  # id-0
        self.assertEqual(stats[fsc.UNEXPECTED_FILES], 1)  # id-1: files without additional metadata
        self.assertEqual(stats[fsc.POSSIBLE_SYNC_ISSUE], 2)  # id-2, id-4
        self.assertEqual(stats[fsc.EXPECTED_GAP], 1)  # id-3
        self.assertEqual(stats['samples'], ['id-2', 'id-4'])

    def test_endpoint_without_records(self):
        with (
            patch.object(fsc.psycopg, 'connect', side_effect=[FakeConnection(), FakeConnection()]),
            patch.object(fsc, 'PostgresConfig'),
            patch.object(fsc, 'file_db_config'),
        ):
            stats = fsc.check_endpoint(make_endpoint(), batch_size=10, sample_size=10)

        self.assertEqual(stats['records'], 0)
        self.assertFalse(fsc.has_possible_sync_issues(stats))


class TestAdditionalMetadataWithoutFiles(unittest.TestCase):
    """A record with additional_metadata (input for the file extractor) but no file rows."""

    def record(self, identifier='a'):
        return {'record_identifier': identifier, 'has_additional_metadata': True}

    def test_supported_provider_is_a_possible_sync_issue(self):
        bucket = fsc.classify_record(
            has_additional_metadata=True, has_files=False, supported=True, uses_additional_metadata=True
        )
        self.assertEqual(bucket, fsc.POSSIBLE_SYNC_ISSUE)

    def test_unsupported_provider_is_not_a_sync_issue(self):
        bucket = fsc.classify_record(
            has_additional_metadata=True, has_files=False, supported=False, uses_additional_metadata=True
        )
        self.assertEqual(bucket, fsc.UNSUPPORTED_PROVIDER)

    def test_supported_provider_stats(self):
        endpoint = make_endpoint()
        stats = fsc.new_stats(endpoint)

        fsc.update_stats(stats, endpoint, [self.record('a'), self.record('b')], {}, sample_size=1)

        self.assertEqual(stats['records'], 2)
        self.assertEqual(stats['with_additional_metadata'], 2)
        self.assertEqual(stats['records_with_files'], 0)
        self.assertEqual(stats['file_rows'], 0)
        self.assertEqual(stats[fsc.POSSIBLE_SYNC_ISSUE], 2)
        self.assertEqual(stats[fsc.IN_SYNC], 0)
        self.assertEqual(stats['samples'], ['a'])
        self.assertTrue(fsc.has_possible_sync_issues(stats))
        self.assertEqual(fsc.possible_sync_issue_percent([stats]), '100.0%')

    def test_unsupported_provider_stats(self):
        endpoint = make_endpoint(code='PANOSC', supported=False)
        stats = fsc.new_stats(endpoint)

        fsc.update_stats(stats, endpoint, [self.record()], {}, sample_size=10)

        self.assertEqual(stats['with_additional_metadata'], 1)
        self.assertEqual(stats[fsc.UNSUPPORTED_PROVIDER], 1)
        self.assertEqual(stats[fsc.POSSIBLE_SYNC_ISSUE], 0)
        self.assertEqual(stats['samples'], [])
        self.assertFalse(fsc.has_possible_sync_issues(stats))

    def test_found_by_check_endpoint_and_shown_in_report(self):
        datasets = FakeConnection(records=[('a', True)])
        files = FakeConnection()

        with (
            patch.object(fsc.psycopg, 'connect', side_effect=[datasets, files]),
            patch.object(fsc, 'PostgresConfig'),
            patch.object(fsc, 'file_db_config'),
        ):
            stats = fsc.check_endpoint(make_endpoint(), batch_size=10, sample_size=10)

        self.assertEqual(stats[fsc.POSSIBLE_SYNC_ISSUE], 1)
        self.assertEqual(stats['samples'], ['a'])

        report = fsc.format_report([stats], only_possible_sync_issues=True)
        self.assertIn('possible_sync_issue: 1 (100.0% of records with additional_metadata)', report)
        self.assertIn('examples of possible_sync_issue: a', report)


class TestFileDbConfig(unittest.TestCase):
    def test_requires_file_db(self):
        with patch.dict(fsc.os.environ, {}, clear=True):
            with self.assertRaises(ValueError):
                fsc.file_db_config()


class TestReport(unittest.TestCase):
    def make_results(self):
        clean, issue = make_endpoint(), make_endpoint(code='MDDB')
        issue['harvest_url'] = 'https://mdposit.example/v2'

        ok_stats = fsc.new_stats(clean)
        fsc.update_stats(ok_stats, clean, [{'record_identifier': 'a', 'has_additional_metadata': True}], {'a': 1}, 10)

        issue_stats = fsc.new_stats(issue)
        fsc.update_stats(issue_stats, issue, [{'record_identifier': 'x', 'has_additional_metadata': True}], {}, 10)

        return [ok_stats, issue_stats]

    def test_report_contains_all_endpoints_and_total(self):
        report = fsc.format_report(self.make_results(), only_possible_sync_issues=False)

        self.assertIn('ZENODO  https://example.org/oai', report)
        self.assertIn('MDDB  https://mdposit.example/v2', report)
        self.assertIn('examples of possible_sync_issue: x', report)
        self.assertIn(
            'TOTAL (2 endpoints): records: 2, with additional_metadata: 2 (100.0%), '
            'records with files: 1, file rows: 1',
            report,
        )
        # 1 of 2 records with additional_metadata (total), 1 of 1 (MDDB), 0 of 1 (ZENODO)
        self.assertIn('possible_sync_issue: 1 (50.0% of records with additional_metadata)', report)
        self.assertIn('possible_sync_issue: 1 (100.0% of records with additional_metadata)', report)
        self.assertIn('possible_sync_issue: 0 (0.0% of records with additional_metadata)', report)

    def test_only_possible_sync_issues(self):
        report = fsc.format_report(self.make_results(), only_possible_sync_issues=True)

        self.assertNotIn('ZENODO', report)
        self.assertIn('MDDB', report)
        self.assertIn('TOTAL (2 endpoints)', report)

    def test_only_possible_sync_issues_without_possible_sync_issues(self):
        report = fsc.format_report(self.make_results()[:1], only_possible_sync_issues=True)

        self.assertIn('No endpoint with possible sync issues', report)

    def test_possible_sync_issue_percent(self):
        endpoint = make_endpoint()
        stats = fsc.new_stats(endpoint)
        records = [{'record_identifier': str(n), 'has_additional_metadata': True} for n in range(4)]
        fsc.update_stats(stats, endpoint, records, {'0': 1, '1': 1, '2': 1}, 10)  # 1 of 4 without files

        self.assertEqual(fsc.possible_sync_issue_percent([stats]), '25.0%')
        self.assertIn('possible_sync_issue: 1 (25.0% of records with additional_metadata)', fsc.format_endpoint(stats))

    def test_possible_sync_issue_percent_ignores_records_without_additional_metadata(self):
        endpoint = make_endpoint()
        stats = fsc.new_stats(endpoint)
        records = [
            {'record_identifier': 'a', 'has_additional_metadata': True},  # possible sync issue
            {'record_identifier': 'b', 'has_additional_metadata': False},
            {'record_identifier': 'c', 'has_additional_metadata': False},
            {'record_identifier': 'd', 'has_additional_metadata': False},
        ]
        fsc.update_stats(stats, endpoint, records, {}, 10)

        self.assertEqual(fsc.possible_sync_issue_percent([stats]), '100.0%')

    def test_possible_sync_issue_percent_without_additional_metadata(self):
        endpoint = make_endpoint()
        stats = fsc.new_stats(endpoint)
        fsc.update_stats(stats, endpoint, [{'record_identifier': 'a', 'has_additional_metadata': False}], {}, 10)

        self.assertIsNone(fsc.possible_sync_issue_percent([stats]))
        self.assertNotIn('of records with additional_metadata', fsc.format_endpoint(stats))

    def test_possible_sync_issue_percent_skips_endpoints_that_do_not_use_additional_metadata(self):
        swiss = make_endpoint(code='SWISS', uses_additional_metadata=False)
        swiss_stats = fsc.new_stats(swiss)
        # no additional_metadata and no files: a possible sync issue for SWISS (always has input), but no ratio
        fsc.update_stats(swiss_stats, swiss, [{'record_identifier': 'a', 'has_additional_metadata': False}], {}, 10)
        self.assertEqual(swiss_stats[fsc.POSSIBLE_SYNC_ISSUE], 1)
        self.assertIsNone(fsc.possible_sync_issue_percent([swiss_stats]))

        other = make_endpoint()
        other_stats = fsc.new_stats(other)
        fsc.update_stats(
            other_stats,
            other,
            [{'record_identifier': n, 'has_additional_metadata': True} for n in ('x', 'y')],
            {'x': 1},
            10,
        )
        # SWISS is left out of the total: 1 of 2, not 2 of 3
        self.assertEqual(fsc.possible_sync_issue_percent([swiss_stats, other_stats]), '50.0%')

    def test_additional_metadata_percentage_is_of_all_records(self):
        endpoint = make_endpoint()
        stats = fsc.new_stats(endpoint)
        records = [
            {'record_identifier': 'a', 'has_additional_metadata': True},
            {'record_identifier': 'b', 'has_additional_metadata': False},
            {'record_identifier': 'c', 'has_additional_metadata': False},
            {'record_identifier': 'd', 'has_additional_metadata': False},
        ]
        fsc.update_stats(stats, endpoint, records, {'a': 1}, 10)

        report = fsc.format_report([stats], only_possible_sync_issues=False)

        # 1 of 4 records, independent of the file rows (the sync status)
        self.assertIn('records: 4, with additional_metadata: 1 (25.0%)', report)
        self.assertIn('records with files: 1, file rows: 1', report)
        self.assertIn(
            'TOTAL (1 endpoints): records: 4, with additional_metadata: 1 (25.0%), records with files: 1', report
        )

    def test_additional_metadata_percentage_without_records(self):
        stats = fsc.new_stats(make_endpoint())

        self.assertIn('records: 0, with additional_metadata: 0 (n/a)', fsc.format_endpoint(stats))

    def test_unsupported_provider_is_marked(self):
        endpoint = make_endpoint(code='PANOSC', supported=False)
        self.assertIn('(file extractor: unsupported)', fsc.format_endpoint(fsc.new_stats(endpoint)))
