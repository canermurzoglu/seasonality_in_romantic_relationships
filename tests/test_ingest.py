from __future__ import annotations

import datetime as dt

import pandas as pd
import pytest

from cuffing.config.loader import load_config
from cuffing.db.connection import connect, init_db
from cuffing.ingest import planner, resolution, runner
from cuffing.ingest.backends.official import (
    OfficialBackend,
    classify_error,
    parse_graph,
    parse_top_topics,
)
from cuffing.ingest.trends_client import (
    AccessDenied,
    GraphResult,
    NotConfigured,
    QuotaExhausted,
    RateLimiter,
    TopicsResult,
    TransientError,
    select_backend,
)

FIRST_WEEK = dt.date(2021, 9, 26)  # Sunday; a 2021-10 .. 2026-10 request returns 265 weeks


def _line(term: str, values: list[int]) -> dict:
    points = [
        {"value": v, "date": str(FIRST_WEEK + dt.timedelta(weeks=i))} for i, v in enumerate(values)
    ]
    return {"term": term, "points": points}


def _seasonal(peak: int, n: int = 265) -> list[int]:
    """Synthetic weekly values with an annual cycle, maximum exactly `peak`."""
    vals = [round(peak * (0.6 + 0.4 * abs(((i % 52) - 26) / 26))) for i in range(n)]
    vals[-1] = 0  # current, incomplete week
    return vals


def fixture(name):
    """Synthetic payloads in the shape of the Trends Research API responses (no real data)."""
    if name == "graph_entity_divorce_DE.json":
        return {"lines": [_line("/m/0b03h", _seasonal(100))]}
    if name == "graph_two_terms_DE.json":
        # the API echoes non-ASCII terms garbled; lines are matched by position
        return {"lines": [_line("�bersetzer", _seasonal(100)), _line("/m/0b03h", _seasonal(9))]}
    if name == "top_topics_scheidung_DE.json":
        return {
            "item": [
                {"title": "Divorce", "mid": "/m/0b03h", "value": 100},
                {"title": "Breakup", "mid": "/m/02kxsb", "value": 4},
            ]
        }
    if name == "error_ip_blocked.json":
        return {
            "error": {
                "code": 403,
                "message": "The provided API key has an IP address restriction.",
                "status": "PERMISSION_DENIED",
                "details": [{"reason": "API_KEY_IP_ADDRESS_BLOCKED"}],
            }
        }
    if name == "error_daily_quota.json":
        return {
            "error": {
                "code": 429,
                "message": "Quota exceeded for quota metric 'queries' and limit 'queries per day'.",
                "status": "RESOURCE_EXHAUSTED",
                "details": [
                    {
                        "reason": "RATE_LIMIT_EXCEEDED",
                        "metadata": {"quota_unit": "1/d/{project}"},
                    }
                ],
            }
        }
    raise KeyError(name)


@pytest.fixture
def cfg():
    return load_config()[0]


def resolved_cfg(cfg):
    """Config copy with every enabled topic resolved (fake MIDs; two in keyword mode)."""
    topics = []
    for i, t in enumerate(cfg.topics.topics):
        mid = "NONE" if t.id in ("get_over_ex", "pdf") else f"/m/x{i}"
        topics.append(t.model_copy(update={"entity_mid": mid}))
    return cfg.model_copy(update={"topics": cfg.topics.model_copy(update={"topics": topics})})


# ------------------------------------------------------------------ parsing / errors


def test_parse_graph_entity_fixture():
    df = parse_graph(fixture("graph_entity_divorce_DE.json"), ["/m/0b03h"])
    assert len(df) == 265 and df["value"].max() == 100
    assert all(pd.Timestamp(w).dayofweek == 6 for w in df["week"])  # Sundays


def test_parse_graph_matches_lines_by_position_despite_garbled_echo():
    df = parse_graph(fixture("graph_two_terms_DE.json"), ["übersetzer", "/m/0b03h"])
    assert set(df.term) == {"übersetzer", "/m/0b03h"}
    assert df[df.term == "/m/0b03h"]["value"].max() < 10  # squashed next to a big term


def test_parse_graph_rejects_wrong_order():
    with pytest.raises(ValueError, match="order mismatch"):
        parse_graph(fixture("graph_two_terms_DE.json"), ["übersetzer", "/m/other"])


def test_parse_top_topics():
    cands = parse_top_topics(fixture("top_topics_scheidung_DE.json"))
    assert cands[0].mid == "/m/0b03h" and cands[0].title == "Divorce" and cands[0].value == 100


def test_classify_errors():
    assert isinstance(classify_error(403, fixture("error_ip_blocked.json")), AccessDenied)
    assert isinstance(classify_error(429, fixture("error_daily_quota.json")), QuotaExhausted)
    assert isinstance(classify_error(429, {"error": {"message": "slow down"}}), TransientError)
    assert isinstance(classify_error(503, {}), TransientError)
    assert isinstance(classify_error(400, {}), ValueError)


# ------------------------------------------------------------------ backends


class FakeResponse:
    def __init__(self, status, body):
        self.status_code, self._body = status, body

    def json(self):
        return self._body


class FakeSession:
    def __init__(self, responses):
        self.responses, self.calls = list(responses), []

    def get(self, url, params=None, headers=None, timeout=None):
        self.calls.append((url, params, headers))
        return self.responses.pop(0)


def no_wait_limiter():
    return RateLimiter(1e9, sleep=lambda s: None)


def test_official_requires_key(cfg):
    with pytest.raises(NotConfigured, match="GOOGLE_TRENDS_API_KEY"):
        OfficialBackend(cfg.settings, {})


def test_official_sends_key_in_header_not_url(cfg):
    session = FakeSession([FakeResponse(200, fixture("graph_entity_divorce_DE.json"))])
    b = OfficialBackend(
        cfg.settings, {"GOOGLE_TRENDS_API_KEY": "secret"}, session, no_wait_limiter()
    )
    b.interest_over_time(["/m/0b03h"], "DE", "2021-10", "2026-09")
    url, params, headers = session.calls[0]
    assert headers == {"X-Goog-Api-Key": "secret"}
    assert "secret" not in url and all("secret" not in str(v) for _, v in params)
    assert ("terms", "/m/0b03h") in params and ("restrictions.geo", "DE") in params


def test_official_retries_transient_then_succeeds(cfg, monkeypatch):
    monkeypatch.setattr("tenacity.nap.time.sleep", lambda s: None)
    session = FakeSession(
        [FakeResponse(503, {}), FakeResponse(200, fixture("top_topics_scheidung_DE.json"))]
    )
    b = OfficialBackend(cfg.settings, {"GOOGLE_TRENDS_API_KEY": "k"}, session, no_wait_limiter())
    assert (
        b.resolve_topic("scheidung", "de", "DE", "2021-10", "2026-09").candidates[0].mid
        == "/m/0b03h"
    )
    assert len(session.calls) == 2


def test_official_daily_quota_not_retried(cfg):
    session = FakeSession([FakeResponse(429, fixture("error_daily_quota.json"))])
    b = OfficialBackend(cfg.settings, {"GOOGLE_TRENDS_API_KEY": "k"}, session, no_wait_limiter())
    with pytest.raises(QuotaExhausted):
        b.interest_over_time(["x"], "DE", "2021-10", "2026-09")
    assert len(session.calls) == 1


def test_select_backend_explains_missing_key(cfg):
    with pytest.raises(NotConfigured, match="official.*GOOGLE_TRENDS_API_KEY"):
        select_backend(cfg.settings, {})
    assert select_backend(cfg.settings, {"GOOGLE_TRENDS_API_KEY": "k"}).name == "official"


# ------------------------------------------------------------------ planner / runner


class FakeBackend:
    """Deterministic backend that records calls."""

    name = "official"

    def __init__(self, weeks):
        self.weeks, self.calls = weeks, []

    def graph_params(self, terms, geo, start, end):
        return {"method": "graph", "terms": list(terms), "geo": geo, "start": start, "end": end}

    def topics_params(self, query, geo, start, end):
        return {"method": "topTopics", "term": query, "geo": geo, "start": start, "end": end}

    def interest_over_time(self, terms, geo, start, end):
        self.calls.append(("graph", tuple(terms), geo))
        rows = [
            {"term": t, "week": w, "value": float(10 + i % 50)}
            for t in terms
            for i, w in enumerate(self.weeks)
        ]
        return GraphResult(pd.DataFrame(rows), {"lines": []}, {})

    def resolve_topic(self, query, lang, geo, start, end):
        self.calls.append(("topics", query, geo))
        return TopicsResult(
            [], {"item": [{"title": "Divorce", "mid": "/m/0b03h", "value": 100}]}, {}
        )


def test_unresolved_topics_refused(cfg):
    topics = [
        t.model_copy(update={"entity_mid": "TODO"}) if t.id == "divorce" else t
        for t in resolved_cfg(cfg).topics.topics
    ]
    unresolved = cfg.model_copy(update={"topics": cfg.topics.model_copy(update={"topics": topics})})
    with pytest.raises(planner.UnresolvedTopicError, match="divorce.*resolve-topics"):
        planner.series_items(unresolved, FakeBackend([]))


def test_plan_counts_and_terms(cfg):
    rc = resolved_cfg(cfg)
    items = planner.series_items(rc, FakeBackend([]))
    by = pd.Series([it.purpose for it in items]).value_counts().to_dict()
    n_topics, n_countries = len(rc.topics.enabled()), len(rc.countries.countries)
    assert by["primary"] == n_topics * n_countries
    assert by["bridge"] == n_countries * -(-(n_topics - 1) // 4)
    assert by["repeat_test"] == 5 * 4 * 2
    assert all(rc.settings.anchor_topic in it.topic_ids for it in items if it.purpose == "bridge")
    us_kw = next(
        it
        for it in items
        if it.purpose == "primary" and it.country == "US" and it.topic_ids == ("get_over_ex",)
    )
    assert " + " in us_kw.terms[0] and "como olvidar a alguien" in us_kw.terms[0]  # en + es
    assert len({it.request_hash for it in items}) == len(items)


def test_repeats_share_hash_with_repeat_test(cfg):
    rc = resolved_cfg(cfg)
    items = planner.series_items(rc, FakeBackend([]), include_repeats=True)
    purposes = {it.purpose for it in items}
    assert "repeat" in purposes and "repeat_test" in purposes
    n = len(rc.topics.enabled()) * len(rc.countries.countries)
    # repeat_test items (indices 1, 2) absorb the identical repeats of those 20 series
    assert sum(it.purpose in ("repeat", "repeat_test") for it in items) == n * (
        rc.settings.repeat_pulls - 1
    )


def test_runner_is_resumable_and_trims_weeks(cfg, tmp_path):
    rc = resolved_cfg(cfg)
    weeks = rc.settings.window.weeks()
    fb = FakeBackend([weeks[0] - dt.timedelta(weeks=2), *weeks])  # two extra leading weeks
    items = [
        it for it in planner.series_items(rc, fb) if it.country == "DE" and it.purpose == "primary"
    ][:3]
    db = tmp_path / "t.duckdb"
    init_db(db)
    with connect(db) as con:
        planner.save_plan(con, items)
        s1 = runner.run(con, fb, items, weeks, daily_cap=100, error_log=tmp_path / "e.jsonl")
        assert s1.done["primary"] == 3 and len(fb.calls) == 3
        s2 = runner.run(con, fb, items, weeks, daily_cap=100, error_log=tmp_path / "e.jsonl")
        assert sum(s2.done.values()) == 0 and len(fb.calls) == 3
        n = con.execute("SELECT count(*) FROM series GROUP BY topic").fetchall()
        assert [r[0] for r in n] == [260, 260, 260]


def test_runner_respects_daily_cap_and_schedule(cfg, tmp_path):
    rc = resolved_cfg(cfg)
    weeks = rc.settings.window.weeks()
    fb = FakeBackend(weeks)
    items = [it for it in planner.series_items(rc, fb) if it.country == "DE"]
    db = tmp_path / "t.duckdb"
    init_db(db)
    with connect(db) as con:
        planner.save_plan(con, items)
        s = runner.run(con, fb, items, weeks, daily_cap=5, error_log=tmp_path / "e.jsonl")
        assert sum(s.done.values()) == 5 and "budget" in s.stopped
        s = runner.run(con, fb, items, weeks, daily_cap=10_000, error_log=tmp_path / "e.jsonl")
        assert s.done["repeat_test"] == 0 and s.skipped_not_due == 8  # due on day +1 and +2
        later = dt.date.today() + dt.timedelta(days=2)
        s = runner.run(
            con, fb, items, weeks, daily_cap=10_000, error_log=tmp_path / "e.jsonl", today=later
        )
        assert s.done["repeat_test"] == 8


def test_runner_stops_on_quota(cfg, tmp_path):
    rc = resolved_cfg(cfg)
    weeks = rc.settings.window.weeks()

    class QuotaBackend(FakeBackend):
        def interest_over_time(self, terms, geo, start, end):
            raise QuotaExhausted("daily quota exhausted")

    fb = QuotaBackend(weeks)
    items = [it for it in planner.series_items(rc, fb) if it.purpose == "primary"][:3]
    db = tmp_path / "t.duckdb"
    init_db(db)
    with connect(db) as con:
        s = runner.run(con, fb, items, weeks, daily_cap=100, error_log=tmp_path / "e.jsonl")
    assert s.stopped.startswith("QuotaExhausted") and s.failed["primary"] == 1
    assert "daily quota" in (tmp_path / "e.jsonl").read_text(encoding="utf-8")


# ------------------------------------------------------------------ resolution


def test_title_similarity():
    assert resolution.title_similarity("Online dating service", "Online dating") == 1.0
    assert resolution.title_similarity("Divorce", "Divorce lawyer") < 0.8  # broader entity
    assert resolution.title_similarity("Google", "Google Translate") < 0.8
    assert resolution.title_similarity("Breakup", "Divorce") < 0.5
    assert resolution.title_similarity("Ice cream", "Ice Cream") == 1.0


def _cands(topic_id, label_title, mid, langs, other=None):
    rows = []
    for i, lang in enumerate(langs):
        t, m = (other if other and i < len(other[2]) and lang in other[2] else (label_title, mid))[
            :2
        ]
        rows.append(
            [topic_id, lang, "XX", "q", 0, t, m, 100, resolution.title_similarity(t, label_title)]
        )
    return rows


def test_summarize_auto_and_ambiguous(cfg):
    langs = sorted(cfg.countries.languages())
    rows = _cands("divorce", "Divorce", "/m/0b03h", langs)
    # breakup: only 5 of 11 languages agree -> ambiguous
    for i, lang in enumerate(langs):
        t, m = ("Breakup", "/m/02kxsb") if i < 5 else ("Heartbreak", "/m/zz")
        rows.append(
            ["breakup", lang, "XX", "q", 0, t, m, 100, resolution.title_similarity(t, "Breakup")]
        )
    df = pd.DataFrame(
        rows,
        columns=["topic_id", "lang", "geo", "query", "rank", "title", "mid", "value", "similarity"],
    )
    _, summ = resolution.summarize(df, cfg)
    s = summ.set_index("topic_id")
    assert s.loc["divorce", "status"] == "auto" and s.loc["divorce", "best_mid"] == "/m/0b03h"
    assert s.loc["breakup", "status"] == "ambiguous" and s.loc["breakup", "n_agree"] == 5
    assert s.loc["tinder", "status"] == "unresolved"


def test_decisions_and_write_mids(config_copy):
    summ = pd.DataFrame(
        [
            ["divorce", "auto", "/m/0b03h", ""],
            ["breakup", "ambiguous", "/m/02kxsb", "accept"],
            ["get_over_ex", "unresolved", "", "keyword"],
            ["crush", "ambiguous", "/m/a", ""],
        ],
        columns=["topic_id", "status", "best_mid", "decision"],
    )
    decisions, problems = resolution.decisions_from_summary(summ)
    assert decisions == {"divorce": "/m/0b03h", "breakup": "/m/02kxsb", "get_over_ex": "NONE"}
    assert problems == ["crush: status ambiguous needs a decision"]
    # topics.yaml already holds real MIDs; write different ones to observe the changes
    path = config_copy / "topics.yaml"
    before = {t.id: t.entity_mid for t in load_config(config_copy)[0].topics.topics}
    new = {"divorce": "/m/test1", "tinder": "NONE", "crush": "TODO"}
    changes = resolution.write_mids(path, new)
    assert sorted(changes) == sorted((k, before[k], v) for k, v in new.items())
    t = load_config(config_copy)[0].topics.by_id()
    assert t["divorce"].entity_mid == "/m/test1" and t["tinder"].mode == "keyword"
    assert t["crush"].mode == "unresolved" and t["breakup"].entity_mid == before["breakup"]
    assert resolution.write_mids(path, new) == []  # idempotent
    assert "# Topics. Validated by" in path.read_text(encoding="utf-8")
