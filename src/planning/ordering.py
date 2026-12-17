from typing import Any


def split_by_dependency(runs: list[dict[str, Any]]) -> tuple[list[str], list[str]]:
    """Returns the harvest urls that should be harvested now as (independent, dependent).

    `runs` are the entries of `GET /harvest_run` — one per endpoint and set, so the same
    harvest url can appear multiple times (once per set). Endpoints with a `depends_on_endpoint_id`
    have to be harvested after all independent endpoints, so their master endpoints
    (e.g. HAL before Zenodo) have a chance to finish first. The order within each group
    is kept, and every harvest url is returned only once (the endpoint is harvested as a
    whole, with one harvest run per set).
    """
    due = [run for run in runs if run.get('should_be_harvested') and run.get('harvest_url') is not None]
    independent = [run['harvest_url'] for run in due if run.get('depends_on_endpoint_id') is None]
    dependent = [run['harvest_url'] for run in due if run.get('depends_on_endpoint_id') is not None]
    return list(dict.fromkeys(independent)), list(dict.fromkeys(dependent))
