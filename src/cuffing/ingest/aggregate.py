"""Aggregation of pulled series: repeats → mean/sd/CV, anchor rescaling, seasonal index."""

from __future__ import annotations

import duckdb
import numpy as np
import pandas as pd

from cuffing.ingest.planner import SERIES_PURPOSES

SEASONAL_WINDOW = 52
SEASONAL_MIN_PERIODS = 26


def seasonal_index(values: pd.Series) -> pd.Series:
    """value / centered rolling 52-week mean (min_periods 26).

    `values` must be ordered by week. Weeks whose rolling mean is 0 get NaN.
    """
    base = values.rolling(SEASONAL_WINDOW, center=True, min_periods=SEASONAL_MIN_PERIODS).mean()
    return values / base.replace(0, np.nan)


def edge_weeks(n: int) -> np.ndarray:
    """Boolean mask of weeks whose centered 52-week window is incomplete."""
    half = SEASONAL_WINDOW // 2
    idx = np.arange(n)
    return (idx < half) | (idx >= n - (SEASONAL_WINDOW - half - 1))


def repeat_stats(series: pd.DataFrame) -> pd.DataFrame:
    """Per (country, topic, week): mean, sd, cv, n_pulls over repeat pulls of the same request."""
    g = series.groupby(["country", "topic", "week"])["value"]
    out = g.agg(mean="mean", sd="std", n_pulls="count").reset_index()
    out["cv"] = out["sd"] / out["mean"].replace(0, np.nan)
    return out


def bridge_factors(primary: pd.DataFrame, bridges: pd.DataFrame, anchor: str) -> pd.DataFrame:
    """Scale factors mapping each primary series onto its country's anchor scale.

    For topic T in bridge group g: k_T = Σ_w primary_T / Σ_w bridge_T; the group's anchor mean
    A_g = mean_w bridge_anchor. rescaled_T = primary_T / k_T / A_g × 100, i.e. a percentage of the
    anchor's mean volume. Returns columns country, topic, factor (= 100 / (k_T · A_g)),
    bridge_max (T's maximum in its bridge, a precision indicator).
    """
    rows = []
    psum = primary.groupby(["country", "topic"])["mean"].sum()
    for (country, _group), g in bridges.groupby(["country", "group_id"]):
        a = g[g.topic == anchor]["value"]
        a_mean = a.mean() if len(a) else np.nan
        for topic, gt in g.groupby("topic"):
            if topic == anchor:
                continue
            bsum, bmax = gt["value"].sum(), gt["value"].max()
            p = psum.get((country, topic), np.nan)
            k = p / bsum if bsum > 0 else np.nan
            factor = 100.0 / (k * a_mean) if k and a_mean and np.isfinite(k) else np.nan
            rows.append([country, topic, factor, bmax])
    out = pd.DataFrame(rows, columns=["country", "topic", "factor", "bridge_max"])
    # the anchor itself: 100 = its own mean volume
    anchors = primary[primary.topic == anchor].groupby("country")["mean"].mean()
    out = pd.concat(
        [
            out,
            pd.DataFrame(
                {
                    "country": anchors.index,
                    "topic": anchor,
                    "factor": 100.0 / anchors.values,
                    "bridge_max": np.nan,
                }
            ),
        ],
        ignore_index=True,
    )
    return out


def build_series_agg(con: duckdb.DuckDBPyConnection, anchor: str) -> pd.DataFrame:
    """Rebuild series_agg from primary/repeat pulls and bridge pulls. Returns the factor table."""
    kinds = ", ".join(f"'{k}'" for k in SERIES_PURPOSES)
    series = con.execute(
        f"SELECT country, topic, week, value FROM series WHERE kind IN ({kinds})"
    ).df()
    bridges = con.execute(
        "SELECT country, topic, week, value, group_id FROM series WHERE kind = 'bridge'"
    ).df()
    agg = repeat_stats(series).sort_values(["country", "topic", "week"])
    agg["seasonal_index"] = agg.groupby(["country", "topic"])["mean"].transform(seasonal_index)
    factors = bridge_factors(agg, bridges, anchor)
    agg = agg.merge(factors[["country", "topic", "factor"]], on=["country", "topic"], how="left")
    agg["rescaled_mean"] = agg["mean"] * agg["factor"]
    con.execute("DELETE FROM series_agg")
    con.register("agg_df", agg)
    con.execute(
        "INSERT INTO series_agg (country, topic, week, mean, sd, cv, n_pulls, rescaled_mean, "
        "seasonal_index) SELECT country, topic, week, mean, sd, cv, n_pulls, rescaled_mean, "
        "seasonal_index FROM agg_df"
    )
    con.unregister("agg_df")
    return factors


def seasonal_strength(values: pd.Series, period: int = 52) -> float:
    """F_s = max(0, 1 - Var(R) / Var(S + R)) from a robust STL on log(value + 1)."""
    from statsmodels.tsa.seasonal import STL

    y = np.log1p(values.astype(float).to_numpy())
    if np.nanstd(y) == 0:
        return 0.0
    res = STL(y, period=period, robust=True).fit()
    denom = np.var(res.seasonal + res.resid)
    return float(max(0.0, 1 - np.var(res.resid) / denom)) if denom > 0 else 0.0
