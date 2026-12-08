from __future__ import annotations

import datetime as dt

import numpy as np
import pandas as pd
import pytest

from cuffing.analysis import circular, null, phase2, seasonality

WEEKS = [dt.date(2021, 10, 10) + dt.timedelta(weeks=i) for i in range(260)]


def _seasonal(peak_iso_week: int, amp: float = 20.0, noise: float = 2.0, seed: int = 0):
    rng = np.random.default_rng(seed)
    woy = seasonality.iso_weeks(WEEKS)
    return 50 + amp * np.cos(2 * np.pi * (woy - peak_iso_week) / 52) + rng.normal(0, noise, 260)


def test_series_metrics_recover_peak_period_and_strength():
    m, fit, prof = seasonality.series_metrics(_seasonal(30), WEEKS)
    # argmax of a broad peak moves by a few weeks with noise (exact without noise)
    assert m["fs"] > 0.9 and abs(m["peak_week"] - 30) <= 3 and abs(m["trough_week"] - 4) <= 3
    assert m["ls_label"] == "annual" and 50 <= m["ls_period"] <= 54
    assert m["peak_trough_ratio"] == pytest.approx(70 / 30, rel=0.15)
    assert len(prof) == 52 and len(fit.resid) == 260
    noise = 50 + np.random.default_rng(1).normal(0, 5, 260)
    assert seasonality.series_metrics(noise, WEEKS)[0]["fs"] < 0.6


def test_iso_weeks_use_monday():
    # Sunday 2024-01-07 starts the week Mon 8 Jan .. Sat 13 Jan = ISO week 2
    assert seasonality.iso_weeks([dt.date(2024, 1, 7)])[0] == 2


def test_bootstrap_ci_reproducible_and_covers_estimate():
    y = _seasonal(10, noise=4)
    lo, hi = seasonality.bootstrap_ci((y, 30, 7))
    assert (lo, hi) == seasonality.bootstrap_ci((y, 30, 7))
    fs = seasonality.series_metrics(y, WEEKS)[0]["fs"]
    assert lo <= fs + 0.05 and lo < hi <= 1


def test_placebo_z_pooled_p_and_bh():
    rows = []
    for c, base in (("AA", 0.3), ("BB", 0.6)):  # different placebo levels per country
        rows += [[c, f"p{i}", base + 0.01 * i] for i in range(10)]
        rows += [[c, "strong", base + 0.5], [c, "weak", base + 0.045]]
    fs = pd.DataFrame(rows, columns=["country", "topic", "fs"])
    z, nl = null.placebo_z(fs, {f"p{i}" for i in range(10)})
    assert len(nl) == 20 and z.notna().all()
    p = null.empirical_p(z, nl)
    strong = p[fs.topic == "strong"]
    assert (strong == 1 / 21).all()  # beats every placebo z in both countries
    assert (p[fs.topic == "weak"] > 0.3).all()
    q = null.bh(pd.Series([0.01, 0.04, 0.03, np.nan]))
    assert q.isna().iloc[3] and (q.iloc[:3] >= [0.01, 0.04, 0.03]).all()


def test_circular_summary_distance_and_xcorr():
    s = circular.circular_summary([10, 10, 10])
    assert s["R"] == pytest.approx(1) and s["mean_week"] == pytest.approx(10)
    assert s["rayleigh_p"] < 0.1
    u = circular.circular_summary(list(range(1, 53)))
    assert u["R"] < 1e-9 and u["rayleigh_p"] > 0.9
    wrap = circular.circular_summary([51, 52, 1, 2])
    assert circular.week_distance(wrap["mean_week"], 52.5) < 0.01
    assert circular.week_distance(1, 52) == 1 and circular.week_distance(1, 27) == 26
    a = np.cos(2 * np.pi * np.arange(52) / 52)
    b = np.roll(a, 5)  # b peaks 5 weeks after a
    assert circular.circular_xcorr(a, b).idxmax() == 5


def _frame(sig_map: dict[tuple[str, str], bool]) -> pd.DataFrame:
    rows = [{"country": c, "topic": t, "family": f, "sig": s} for (c, (t, f)), s in sig_map.items()]
    return pd.DataFrame(rows)


def test_gate_per_family():
    countries = [f"C{i}" for i in range(10)]
    sig = {}
    for i, c in enumerate(countries):
        sig[(c, ("dating", "formation"))] = i < 6  # 60%: passes
        sig[(c, ("divorce", "dissolution"))] = i < 5  # 50%: fails
    g = phase2.gate(_frame(sig))
    assert g["families"]["formation"]["pass"] and not g["families"]["dissolution"]["pass"]
    assert g["decision"] == "PARTIAL" and g["families"]["formation"]["passed"] == countries[:6]
    assert phase2.gate(_frame(sig), exclude=("C0",))["families"]["formation"]["share"] == 5 / 9


def test_control_checks():
    rows = []
    for c in phase2.NORTH + phase2.SOUTH:
        south = c in phase2.SOUTH
        rows.append(
            {
                "country": c,
                "topic": "ice_cream",
                "family": "control_climate",
                "sig": True,
                "peak_week": 2 if south else 28,
            }
        )
        rows.append(
            {
                "country": c,
                "topic": "christmas_tree",
                "family": "control_calendar",
                "sig": True,
                "peak_week": 51,
            }
        )
    out = phase2.control_checks(pd.DataFrame(rows))  # fmt: skip
    assert out["C3"]["table"].iloc[0]["delta"] == pytest.approx(26)
    assert out["all_pass"]


def test_noise_guard_separates_aligned_pattern_from_noise():
    y = np.log1p(_seasonal(20, amp=10, noise=3))
    fit = seasonality.stl_fit(y)
    assert seasonality.noise_test(y, fit.trend, seed=1) <= 0.01
    rng = np.random.default_rng(3)
    yn = np.log1p(50 + rng.normal(0, 5, 260))
    fn = seasonality.stl_fit(yn)
    assert seasonality.noise_test(yn, fn.trend, seed=1) > 0.05


def test_excess_profiles_leave_one_out():
    from cuffing.analysis.excess import excess_profiles

    weeks = range(1, 53)
    rows = []
    for t, shift in (("p1", 0.0), ("p2", 0.2), ("p3", 0.4), ("love", 1.0)):
        rows += [["AA", t, w, shift + (0.5 if w == 10 and t == "love" else 0.0)] for w in weeks]
    prof = pd.DataFrame(rows, columns=["country", "topic", "iso_week", "value"])
    exc, bases = excess_profiles(prof, {"p1", "p2", "p3"})
    love = exc[exc.topic == "love"].set_index("iso_week").excess
    assert love[10] == pytest.approx(1.5 - 0.2) and love[1] == pytest.approx(1.0 - 0.2)
    p1 = exc[exc.topic == "p1"].set_index("iso_week").excess
    assert p1[1] == pytest.approx(0.0 - 0.3)  # p1 minus the mean of p2 and p3 only
    assert bases[("AA", "p1")].iloc[0] == pytest.approx(0.3)
