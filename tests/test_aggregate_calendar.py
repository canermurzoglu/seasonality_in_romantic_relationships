from __future__ import annotations

import datetime as dt

import numpy as np
import pandas as pd
import pytest

from cuffing.config.loader import load_config
from cuffing.config.models import Event
from cuffing.ingest.aggregate import (
    bridge_factors,
    edge_weeks,
    repeat_stats,
    seasonal_index,
    seasonal_strength,
)
from cuffing.ingest.calendars import (
    daily_values,
    event_days,
    nth_weekday,
    openholidays_values,
    rule_dates,
    weekly_calendar,
)


@pytest.fixture(scope="module")
def cfg():
    return load_config()[0]


def test_seasonal_index_flat_and_seasonal():
    flat = pd.Series([50.0] * 260)
    assert np.allclose(seasonal_index(flat), 1.0)
    t = np.arange(260)
    wave = pd.Series(50 + 10 * np.sin(2 * np.pi * t / 52))
    si = seasonal_index(wave)
    assert si.notna().all()
    mid = si.iloc[52:208]
    assert abs(mid.mean() - 1) < 0.01 and mid.max() == pytest.approx(1.2, abs=0.01)
    assert edge_weeks(260).sum() == 51 and not edge_weeks(260)[26:234].any()


def test_repeat_stats():
    df = pd.DataFrame(
        {"country": "DE", "topic": "x", "week": [1, 1, 1, 2], "value": [10.0, 12.0, 14.0, 5.0]}
    )
    out = repeat_stats(df).set_index("week")
    assert out.loc[1, "mean"] == 12 and out.loc[1, "n_pulls"] == 3
    assert out.loc[1, "cv"] == pytest.approx(2 / 12)
    assert np.isnan(out.loc[2, "sd"])


def test_anchor_rescaling_recovers_true_ratio():
    # true volumes: topic T = 0.2 × anchor A, both flat with noise-free seasonality
    weeks = list(range(10))
    a_true = np.full(10, 1000.0)
    t_true = 0.2 * a_true * (1 + 0.1 * np.sin(np.arange(10)))
    # primary pull of T alone: normalized to its own max = 100
    primary = pd.DataFrame(
        {"country": "DE", "topic": "T", "week": weeks, "mean": 100 * t_true / t_true.max()}
    )
    primary = pd.concat(
        [primary, pd.DataFrame({"country": "DE", "topic": "A", "week": weeks, "mean": 100.0})]
    )
    # bridge pull of T + A: normalized to the max of both (= A)
    scale = 100 / max(a_true.max(), t_true.max())
    bridges = pd.concat(
        [
            pd.DataFrame({"country": "DE", "topic": "T", "week": weeks, "value": t_true * scale}),
            pd.DataFrame({"country": "DE", "topic": "A", "week": weeks, "value": a_true * scale}),
        ]
    ).assign(group_id="g1")
    f = bridge_factors(primary, bridges, anchor="A").set_index("topic")
    rescaled = primary[primary.topic == "T"]["mean"].to_numpy() * f.loc["T", "factor"]
    assert np.allclose(rescaled, 100 * t_true / a_true.mean())  # % of anchor mean volume
    assert f.loc["T", "bridge_max"] == pytest.approx(t_true.max() * scale)


def test_seasonal_strength_separates_signal_from_noise():
    rng = np.random.default_rng(0)
    t = np.arange(260)
    seasonal = pd.Series(50 + 20 * np.sin(2 * np.pi * t / 52) + rng.normal(0, 2, 260))
    noise = pd.Series(50 + rng.normal(0, 5, 260))
    # STL with period 52 absorbs part of pure noise into the seasonal term (F_s ~ 0.3), which
    # is why Phase 2 compares against a placebo null rather than against zero.
    assert seasonal_strength(seasonal) > 0.8 > 0.5 > seasonal_strength(noise)


def test_nth_weekday():
    assert nth_weekday(2024, 11, "thursday", 4) == dt.date(2024, 11, 28)
    assert nth_weekday(2024, 5, "monday", -1) == dt.date(2024, 5, 27)


@pytest.mark.parametrize(
    ("event_id", "country", "expected"),
    [
        ("ramadan", "TR", dt.date(2024, 3, 11)),
        ("eid_al_fitr", "EG", dt.date(2024, 4, 10)),
        ("eid_al_adha", "ID", dt.date(2024, 6, 16)),
        ("lunar_new_year", "ID", dt.date(2024, 2, 10)),
        ("easter", "DE", dt.date(2024, 3, 29)),  # Good Friday (Easter Sunday 31 March - 2)
        ("black_friday", "US", dt.date(2024, 11, 29)),
        ("carnival_br", "BR", dt.date(2024, 2, 10)),
        ("diwali", "IN", dt.date(2024, 10, 31)),
        ("valentines_day", "DE", dt.date(2024, 2, 14)),
        ("white_day", "JP", dt.date(2024, 3, 14)),
    ],
)
def test_event_dates_2024(cfg, event_id, country, expected):
    event = {e.id: e for e in cfg.events.events}[event_id]
    assert rule_dates(event, 2024, country) == [expected]


def test_event_days_span_and_weekly_shares(cfg):
    ev = {e.id: e for e in cfg.events.events}
    days = event_days(ev["ramadan"], [2024], "TR")
    assert days[0] == dt.date(2024, 3, 11) and len(days) == 29
    weeks = [dt.date(2024, 2, 4) + dt.timedelta(weeks=i) for i in range(12)]
    cal = weekly_calendar(cfg, weeks, FakeExt())
    tr = cal[(cal.country == "TR") & (cal.variable == "ev_ramadan")].set_index("week")["value"]
    assert tr[dt.date(2024, 3, 10)] == pytest.approx(6 / 7)  # Mon 11 .. Sat 16 March
    assert tr[dt.date(2024, 3, 17)] == 1.0
    br = cal[(cal.country == "BR")]
    assert "ev_valentines_day" not in set(br.variable)  # excluded for Brazil
    de = cal[(cal.country == "DE") & (cal.variable == "evd_valentines_day")].set_index("week")
    assert de.loc[dt.date(2024, 2, 11), "value"] == 1.0
    assert "public_holidays" in set(cal.variable)


class FakeExt:
    """Stand-in for ExternalCalendars: no network, deterministic values."""

    def school_holidays(self, country, years):
        return [
            {"startDate": "2024-07-01", "endDate": "2024-08-31", "nationwide": True,
             "name": [{"language": "EN", "text": "Summer Holidays"}]},
        ]  # fmt: skip

    def stringency(self, country, index="StringencyIndex"):
        days = pd.date_range("2021-10-01", "2022-12-31").date
        return pd.Series(50.0, index=days)


def _entry(start, end, name="Summer Holidays", subs=(), groups=(), tags=(), nationwide=False):
    return {
        "startDate": start, "endDate": end, "nationwide": nationwide,
        "name": [{"language": "EN", "text": name}], "tags": list(tags),
        "subdivisions": [{"code": c} for c in subs], "groups": [{"code": g} for g in groups],
    }  # fmt: skip


def test_openholidays_weights_exceptions_and_groups():
    rule = Event.model_validate(
        {
            "id": "x",
            "name": "x",
            "type": "school",
            "countries": "all",
            "source": "test",
            "rule": {
                "kind": "openholidays",
                "name_pattern": "^summer",
                "weights_source": "t",
                "weights": {"DE-AA": 0.75, "DE-BB": 0.25},
                "exclude_groups": ["DE-BB-VOC"],
            },
        }  # fmt: skip
    ).rule
    entries = [
        _entry("2024-07-01", "2024-07-02", subs=["DE-AA"]),
        _entry("2024-07-02", "2024-07-03", subs=["DE-BB"], groups=["DE-BB-GEN"]),
        _entry("2024-07-10", "2024-07-20", subs=["DE-BB"], groups=["DE-BB-VOC"]),  # excluded
        _entry("2024-07-10", "2024-07-20", subs=["DE-AA"], tags=["Exception"]),  # excluded
        _entry("2024-07-05", "2024-07-05", name="Autumn Holidays", nationwide=True),  # name
        _entry("2024-12-24", "2024-12-24", name="Summer holidays", nationwide=True),
    ]
    v = openholidays_values(rule, entries)
    assert v[dt.date(2024, 7, 1)] == 0.75 and v[dt.date(2024, 7, 2)] == 1.0
    assert v[dt.date(2024, 7, 3)] == 0.25 and v[dt.date(2024, 12, 24)] == 1.0
    assert dt.date(2024, 7, 5) not in v and dt.date(2024, 7, 15) not in v


def test_range_rules_and_by_country(cfg):
    ev = {e.id: e for e in cfg.events.events}
    summer = ev["school_summer_break"]
    tr = event_days(summer, [2024], "TR")
    assert tr[0] == dt.date(2024, 6, 15) and tr[-1] == dt.date(2024, 9, 8)
    br = event_days(summer, [2024], "BR")  # wraps into the next year
    assert br[0] == dt.date(2024, 12, 20) and br[-1] == dt.date(2025, 2, 5)
    assert summer.rule.rules["US"].precision == "typical"
    assert summer.rule.rules["DE"].precision == "official_regional"
    assert event_days(ev["school_midyear_break"], [2024], "DE") == []  # not in scope / no rule
    pl = daily_values(summer, [2024], "PL", FakeExt())
    assert len(pl) == 62 and set(pl.values()) == {1.0}
    covid = daily_values(ev["covid_restrictions"], [2022], "NL", FakeExt())
    assert covid[dt.date(2022, 1, 1)] == 0.5


def test_weekly_values_are_daily_means(cfg):
    weeks = [dt.date(2022, 12, 18) + dt.timedelta(weeks=i) for i in range(4)]
    cal = weekly_calendar(cfg, weeks, FakeExt())
    c = cal[(cal.country == "DE") & (cal.variable == "ev_covid_restrictions")]
    c = c.set_index("week")["value"]
    assert c[dt.date(2022, 12, 18)] == pytest.approx(0.5)
    assert c[dt.date(2022, 12, 25)] == pytest.approx(0.5)  # 25..31 Dec, all inside the data
    assert np.isnan(c[dt.date(2023, 1, 1)])  # after the dataset ends: missing, not 0
