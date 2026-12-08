from __future__ import annotations

import numpy as np
import pandas as pd

from cuffing.config.loader import load_config
from cuffing.db.connection import connect, init_db, insert_raw_pull
from cuffing.ingest.quality import compute_flags, series_status
from cuffing.reporting.phase1 import md_table


def test_flags_and_status(tmp_path):
    cfg, _ = load_config()
    weeks = cfg.settings.window.weeks()
    t = np.arange(len(weeks))
    good = 50 + 20 * np.sin(2 * np.pi * t / 52)
    zeros = np.where(t % 3 == 0, 0.0, 5.0)  # 1/3 zero weeks
    coarse = np.where(t % 2 == 0, 1.0, 2.0)  # 2 distinct values
    rows = []
    for country, topic, values in (
        ("DE", "divorce", good),
        ("DE", "breakup", zeros),
        ("DE", "tinder", coarse),
        ("JP", "divorce", good),  # low Google share country
    ):
        rows += [[country, topic, w, v, None, 1] for w, v in zip(weeks, values, strict=True)]
    agg = pd.DataFrame(rows, columns=["country", "topic", "week", "mean", "cv", "n_pulls"])
    db = tmp_path / "q.duckdb"
    init_db(db)
    with connect(db) as con:
        con.register("a", agg)
        con.execute(
            "INSERT INTO series_agg (country, topic, week, mean, cv, n_pulls) SELECT * FROM a"
        )
        flags = compute_flags(con, cfg)
        stored = con.execute("SELECT count(*) FROM flags").fetchone()[0]
    assert stored == len(flags)
    status = series_status(cfg, flags).set_index(["country", "topic"])
    assert status.loc[("DE", "divorce"), "status"] == "green"
    assert status.loc[("DE", "breakup"), "status"] == "red"
    assert "zero_share" in status.loc[("DE", "breakup"), "reasons"]
    assert "distinct_values" in status.loc[("DE", "tinder"), "reasons"]
    assert status.loc[("JP", "divorce"), "status"] == "amber"
    assert status.loc[("NL", "divorce"), "reasons"] == "missing"  # no data at all
    assert len(status) == len(cfg.countries.countries) * len(cfg.topics.enabled())


def test_md_table():
    md = md_table(pd.DataFrame({"a": [1, 2], "b": [0.12345, "x"]}))
    assert md.splitlines() == ["| a | b |", "|---|---|", "| 1 | 0.123 |", "| 2 | x |"]


def test_profile_reliability_and_diagnosis(tmp_path):
    from cuffing.ingest.quality import diagnose_keyword_entity, profile_reliability

    cfg, _ = load_config()
    weeks = pd.Series(cfg.settings.window.weeks())
    t = np.arange(len(weeks))
    rng = np.random.default_rng(1)
    seasonal = 50 + 20 * np.cos(2 * np.pi * t / 52.18)
    noise = lambda: 50 + 5 * rng.standard_normal(len(t))  # noqa: E731
    assert profile_reliability(pd.Series(seasonal), weeks) > 0.9
    assert profile_reliability(pd.Series(noise()), weeks) < 0.5
    cases = {  # topic: (entity, keyword)
        "divorce": (seasonal, seasonal + rng.standard_normal(len(t))),
        "breakup": (seasonal, 50 - 20 * np.cos(2 * np.pi * t / 52.18)),  # opposite phase
        "crush": (noise(), noise()),
    }
    agg = [[c, w, v, None, 1] for c, (e, _) in cases.items() for w, v in zip(weeks, e, strict=True)]
    kw = [[c, w, v] for c, (_, k) in cases.items() for w, v in zip(weeks, k, strict=True)]
    db = tmp_path / "d.duckdb"
    init_db(db)
    with connect(db) as con:
        con.register("a", pd.DataFrame(agg, columns=["topic", "week", "mean", "cv", "n_pulls"]))
        con.execute(
            "INSERT INTO series_agg (country, topic, week, mean, cv, n_pulls) SELECT 'DE', * FROM a"
        )
        pid = insert_raw_pull(con, backend="test", params={}, repeat_index=0, payload={})
        con.register("k", pd.DataFrame(kw, columns=["topic", "week", "value"]))
        con.execute(
            "INSERT INTO series (country, topic, week, value, pull_id, kind) "
            "SELECT 'DE', topic, week, value, ?, 'keyword_compare' FROM k",
            [pid],
        )
        d = diagnose_keyword_entity(con, cfg).set_index("topic")
    assert d.loc["divorce", "diagnosis"] == "agree" and d.loc["divorce", "r_weekly"] > 0.9
    assert d.loc["breakup", "diagnosis"] == "genuine_disagreement"
    assert d.loc["crush", "diagnosis"] == "weak_seasonality"
