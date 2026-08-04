"""The chart's initdb copy must match this service's schema.

They are separate files because Helm cannot read outside its chart directory,
and they drifted: the chart copy of the leaderboards schema was missing
`notified_at`, so every EKS database was created without it and every
/submit returned 500 — no real user reached the production leaderboard
(RND-029). Nothing caught it, because only ./start replays the migration and
that runs on the local cluster.
"""

import pathlib

_ROOT = pathlib.Path(__file__).resolve().parent.parent.parent
_SERVICE = _ROOT / "leaderboards" / "schema.sql"
_CHART = _ROOT / "helm" / "postgres-leaderboards" / "files" / "initdb" / "01-schema.sql"


def test_chart_initdb_matches_the_service_schema():
    assert _SERVICE.exists(), _SERVICE
    assert _CHART.exists(), _CHART
    assert _SERVICE.read_text() == _CHART.read_text(), (
        "helm/postgres-leaderboards/files/initdb/01-schema.sql has drifted from "
        "leaderboards/schema.sql — copy the service schema over it"
    )
