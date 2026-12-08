from __future__ import annotations

import datetime as dt

import pandas as pd
import pytest

from cuffing.analysis import supplementary
from cuffing.config.loader import load_config
from cuffing.db.connection import connect, init_db, insert_raw_pull
from cuffing.ingest.backends.official import OfficialBackend
from cuffing.ingest.trends_client import GraphResult


@pytest.fixture
def cfg():
    return load_config()[0]


def _weekly(value: float = 10.0) -> pd.Series:
    weeks = [dt.date(2021, 10, 10) + dt.timedelta(weeks=i) for i in range(260)]
    return pd.Series(value, index=weeks)


def test_event_ratio_detects_event_week_and_can_skip_burst():
    s = _weekly()
    for y in range(2022, 2027):  # Valentine's week twice the surrounding level
        s[supplementary.robustness._week_of(dt.date(y, 2, 14))] = 21.0
    assert supplementary.event_ratio(s, 2, 14) == pytest.approx(0.693, abs=0.01)
    s[supplementary.robustness._week_of(dt.date(2022, 2, 14))] = 10.0  # inside the burst window
    with_burst = supplementary.event_ratio(s, 2, 14)
    without = supplementary.event_ratio(s, 2, 14, skip_burst=True)
    assert with_burst < without == pytest.approx(0.693, abs=0.01)


class FakeClient:
    """Returns a flat series for the frozen window; records requests."""

    name = "official"

    def __init__(self, cfg):
        self.cfg, self.calls = cfg, []

    def interest_over_time(self, terms, geo, start, end):
        self.calls.append(geo)
        weeks = self.cfg.settings.window.weeks()
        points = [{"value": 50, "date": str(w)} for w in weeks]
        payload = {"lines": [{"term": terms[0], "points": points}]}
        frame = pd.DataFrame({"term": terms[0], "week": weeks, "value": 50.0})
        params = OfficialBackend.graph_params(None, terms, geo, start, end)
        return GraphResult(frame, payload, params)


def test_pull_once_per_day_and_loads_only_this_topic(cfg, tmp_path, monkeypatch):
    db = tmp_path / "t.duckdb"
    init_db(db)
    con = connect(db)
    start, end = cfg.settings.window.request_months()
    other = OfficialBackend.graph_params(None, ["/m/other"], "DE", start, end)
    insert_raw_pull(con, backend="official", params=other, repeat_index=0, payload={"lines": []})

    client = FakeClient(cfg)
    supplementary.pull(con, cfg, client)
    assert len(client.calls) == 14
    supplementary.pull(con, cfg, client)  # same day: nothing due
    assert len(client.calls) == 14

    class Tomorrow(dt.date):
        @classmethod
        def today(cls):
            return dt.date(2099, 1, 1)

    monkeypatch.setattr(supplementary.dt, "date", Tomorrow)
    supplementary.pull(con, cfg, client)
    assert len(client.calls) == 28
    stored = supplementary.stored_pulls(con, cfg)
    assert len(stored) == 28 and set(stored.repeat) == {0, 1}

    series = supplementary.load_series(con, cfg)
    assert len(series) == 14 * 260 and (series.n_pulls == 2).all() and (series["mean"] == 50).all()
