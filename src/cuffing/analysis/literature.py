"""Comparison with two earlier Google Trends studies (exploratory, not pre-registered).

1. Markey & Markey (2013): their method (monthly means, linear detrending, a 6-month cosine
   fitted by least squares) applied to every usable series and to the supplementary topic.
2. Wood et al. (2017): Ramadan and Eid al-Fitr weeks in the three Muslim-majority countries,
   for the supplementary topic, relationship topics and everyday searches.
"""

from __future__ import annotations

import datetime as dt

import duckdb
import numpy as np
import pandas as pd
from hijridate import Hijri
from scipy import stats

from cuffing.analysis import supplementary
from cuffing.config.models import ProjectConfig

FIRST_MONTH, LAST_MONTH = "2021-11", "2026-08"  # complete months of the frozen window
MUSLIM_MAJORITY = ("TR", "EG", "ID")
HIJRI_YEARS = range(1443, 1448)  # Ramadan and Eid al-Fitr 2022-2026


def _series(con: duckdb.DuckDBPyConnection, cfg: ProjectConfig) -> pd.DataFrame:
    """Weekly means of all usable series plus the supplementary topic (if pulled)."""
    seas = con.execute("SELECT country, topic, family FROM seasonality").df()
    agg = con.execute("SELECT country, topic, week, mean FROM series_agg").df()
    agg = agg.merge(seas, on=["country", "topic"])
    try:
        s = supplementary.load_series(con, cfg)
        topic = cfg.settings.supplementary.topic
        agg = pd.concat([agg, s[["country", "week", "mean"]].assign(topic=topic, family=topic)],
                        ignore_index=True)  # fmt: skip
    except ValueError:
        pass
    agg["week"] = pd.to_datetime(agg.week).dt.date
    return agg


def harmonic_fit(monthly: np.ndarray, period: float) -> tuple[float, float, float, float]:
    """Markey & Markey's model on one monthly series.

    Values -> % deviation from the series mean -> linear trend removed -> OLS fit of
    a cos + b sin with the given period (months). Returns (R^2, F-test p, amplitude in % of the
    mean, peak offset in months from the first month).
    """
    y = 100 * (np.asarray(monthly, float) / np.mean(monthly) - 1)
    t = np.arange(len(y))
    y = y - np.polyval(np.polyfit(t, y, 1), t)
    x = np.column_stack([np.ones_like(t), np.cos(2 * np.pi * t / period),
                         np.sin(2 * np.pi * t / period)])  # fmt: skip
    beta, *_ = np.linalg.lstsq(x, y, rcond=None)
    r2 = 1 - (y - x @ beta).var() / y.var()
    k, n = 2, len(y)
    p = float(stats.f.sf((r2 / k) / ((1 - r2) / (n - k - 1)), k, n - k - 1))
    amp = float(np.hypot(beta[1], beta[2]))
    peak = float((np.arctan2(beta[2], beta[1]) * period / (2 * np.pi)) % period)
    return float(r2), p, amp, peak


def markey(con: duckdb.DuckDBPyConnection, cfg: ProjectConfig) -> pd.DataFrame:
    """6-month (and 12-month) cosine fit per series, as in Markey & Markey (2013)."""
    agg = _series(con, cfg)
    agg["month"] = pd.to_datetime(agg.week).dt.to_period("M")
    rows = []
    for (c, topic, fam), g in agg.groupby(["country", "topic", "family"]):
        m = g.groupby("month")["mean"].mean()
        m = m[(m.index >= pd.Period(FIRST_MONTH, "M")) & (m.index <= pd.Period(LAST_MONTH, "M"))]
        if m.mean() <= 0:
            continue
        r2, p, amp, peak = harmonic_fit(m.to_numpy(), 6)
        r2_12, p_12, _, _ = harmonic_fit(m.to_numpy(), 12)
        first = m.index[0].month
        peaks = sorted({int((first - 1 + peak + k * 6) % 12) + 1 for k in (0, 1)})
        rows.append({"country": c, "topic": topic, "family": fam, "months": len(m),
                     "r2_6": r2, "p_6": p, "amplitude_pct": amp, "peak_months": peaks,
                     "r2_12": r2_12, "p_12": p_12})  # fmt: skip
    return pd.DataFrame(rows)


def sunday(d: dt.date) -> dt.date:
    """Start (Sunday) of the week containing d."""
    return d - dt.timedelta(days=(d.weekday() + 1) % 7)


def ramadan_eid_dates() -> list[tuple[dt.date, dt.date]]:
    """(first day of Ramadan, Eid al-Fitr) per Hijri year, Umm al-Qura calendar."""
    out = []
    for hy in HIJRI_YEARS:
        rs, eid = Hijri(hy, 9, 1).to_gregorian(), Hijri(hy, 10, 1).to_gregorian()
        out.append((dt.date(rs.year, rs.month, rs.day), dt.date(eid.year, eid.month, eid.day)))
    return out


def ramadan_eid(con: duckdb.DuckDBPyConnection, cfg: ProjectConfig) -> pd.DataFrame:
    """Ramadan dip and Eid peak per family and country, on their own and vs everyday searches.

    Ramadan: mean of the 3 full Ramadan weeks vs the 8 weeks before Ramadan. Eid: the Eid week
    vs weeks +2 to +5 after it (not the weeks before, which fall in Ramadan). Log ratios of
    (value + 1), averaged over years and over the topics of a family.
    """
    agg = _series(con, cfg)
    agg = agg[agg.country.isin(MUSLIM_MAJORITY)]
    dates = ramadan_eid_dates()
    rows = []
    for (c, topic, fam), g in agg.groupby(["country", "topic", "family"]):
        s = g.set_index("week")["mean"]
        eid_r, ram_r = [], []
        for rs, eid in dates:
            e = sunday(eid)
            after = [e + dt.timedelta(weeks=k) for k in range(2, 6)]
            ram = [sunday(rs) + dt.timedelta(weeks=k) for k in range(1, 4)]
            before = [sunday(rs) - dt.timedelta(weeks=k) for k in range(1, 9)]
            if e in s.index and all(a in s.index for a in after):
                eid_r.append(np.log((s[e] + 1) / (np.mean([s[a] for a in after]) + 1)))
            if all(w in s.index for w in ram + before):
                ram_r.append(np.log((np.mean([s[w] for w in ram]) + 1)
                                    / (np.mean([s[b] for b in before]) + 1)))  # fmt: skip
        rows.append({"country": c, "topic": topic, "family": fam,
                     "eid": np.mean(eid_r) if eid_r else np.nan,
                     "ramadan": np.mean(ram_r) if ram_r else np.nan})  # fmt: skip
    df = pd.DataFrame(rows)
    fam = df.groupby(["family", "country"])[["eid", "ramadan"]].mean()
    out = []
    for (f, c), r in fam.iterrows():
        pl = fam.loc[("placebo", c)]
        out.append({"family": f, "country": c,
                    "ramadan_pct": 100 * np.expm1(r.ramadan),
                    "ramadan_vs_placebo_pct": 100 * np.expm1(r.ramadan - pl.ramadan),
                    "eid_pct": 100 * np.expm1(r.eid),
                    "eid_vs_placebo_pct": 100 * np.expm1(r.eid - pl.eid)})  # fmt: skip
    return pd.DataFrame(out)
