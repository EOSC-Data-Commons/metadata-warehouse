import unittest

from src.planning.ordering import split_by_dependency


def run(url, due=True, depends_on=None):
    return {'harvest_url': url, 'should_be_harvested': due, 'depends_on_endpoint_id': depends_on}


class TestSplitByDependency(unittest.TestCase):
    def test_empty(self):
        self.assertEqual(split_by_dependency([]), ([], []))

    def test_dependent_endpoints_are_separated_and_order_is_kept(self):
        runs = [run('zenodo', depends_on='hal-id'), run('a'), run('hal'), run('dryad', depends_on='x'), run('b')]
        self.assertEqual(split_by_dependency(runs), (['a', 'hal', 'b'], ['zenodo', 'dryad']))

    def test_endpoints_not_due_are_skipped(self):
        self.assertEqual(split_by_dependency([run('a', due=False), run('b')]), (['b'], []))

    def test_entries_without_url_are_skipped(self):
        self.assertEqual(split_by_dependency([run(None), run('b')]), (['b'], []))

    def test_duplicate_urls_are_returned_once(self):
        # GET /harvest_run returns one entry per endpoint and set, so the same
        # harvest url can appear multiple times
        runs = [run('a'), run('a'), run('b')]
        self.assertEqual(split_by_dependency(runs), (['a', 'b'], []))

    def test_url_due_for_one_set_only_is_returned_once(self):
        # an endpoint is due when at least one of its sets is due
        runs = [run('a', due=False), run('a', due=True)]
        self.assertEqual(split_by_dependency(runs), (['a'], []))

    def test_duplicate_dependent_urls_are_returned_once(self):
        runs = [run('zenodo', depends_on='hal-id'), run('zenodo', depends_on='hal-id')]
        self.assertEqual(split_by_dependency(runs), ([], ['zenodo']))


if __name__ == '__main__':
    unittest.main()
