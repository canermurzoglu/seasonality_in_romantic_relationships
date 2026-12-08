"""Series-level quality flags and the green/amber/red status used for Gate 1a."""

from __future__ import annotations

import duckdb
import numpy as np
import pandas as pd

from cuffing.config.models import ProjectConfig
from cuffing.ingest.aggregate import edge_weeks, seasonal_index

RED_FLAGS = ("zero_share", "mean_cv", "distinct_values", "missing")
AMBER_FLAGS = ("keyword_mode", "low_google_share", "keyword_entity_disagreement")
INFO_FLAGS = ("bridge_low_precision",)


def mean_profile(si: pd.Series, weeks: pd.Series) -> pd.Series:
    """52-week mean profile of a seasonal index (week-of-year 1..52 by ISO calendar week)."""
    woy = pd.to_datetime(weeks).dt.isocalendar().week.clip(upper=52).to_numpy()
    return pd.Series(si.to_numpy()).groupby(woy).mean()


def compute_flags(
    con: duckdb.DuckDBPyConnection, cfg: ProjectConfig, factors: pd.DataFrame | None = None
) -> pd.DataFrame:
    """Evaluate all flags for every enabled country × topic series; rebuild the flags table."""
    q = cfg.settings.quality
    n_weeks = cfg.settings.window.n_weeks
    agg = con.execute("SELECT country, topic, week, mean, cv, n_pulls FROM series_agg").df()
    compare = con.execute(
        "SELECT country, topic, week, avg(value) AS value FROM series "
        "WHERE kind = 'keyword_compare' GROUP BY ALL"
    ).df()
    topics = cfg.topics.by_id()
    countries = cfg.countries.by_iso2()
    rows: list[list] = []

    def flag(c, t, name, value, threshold, details=""):
        rows.append([c, t, name, None if value is None else float(value), threshold, details])

    for c in countries:
        for t in cfg.topics.enabled():
            s = agg[(agg.country == c) & (agg.topic == t.id)].sort_values("week")
            if len(s) < n_weeks:
                flag(c, t.id, "missing", len(s), n_weeks, f"{len(s)} of {n_weeks} weeks")
                if s.empty:
                    continue
            zero = (s["mean"] == 0).mean()
            if zero > q.max_zero_share:
                flag(c, t.id, "zero_share", zero, q.max_zero_share)
            distinct = s["mean"].round(6).nunique()
            if distinct < q.min_distinct_values:
                flag(c, t.id, "distinct_values", distinct, q.min_distinct_values)
            if s["n_pulls"].max() > 1:
                mcv = s["cv"].mean()
                if mcv > q.max_mean_cv:
                    flag(c, t.id, "mean_cv", mcv, q.max_mean_cv)
            if topics[t.id].mode == "keyword":
                flag(
                    c, t.id, "keyword_mode", None, None, "no suitable entity; keyword OR-expression"
                )
            if countries[c].google_share_flag == "low":
                flag(
                    c,
                    t.id,
                    "low_google_share",
                    countries[c].google_share_pct,
                    q.min_google_share_pct,
                )
            k = compare[(compare.country == c) & (compare.topic == t.id)].sort_values("week")
            if len(k) == len(s) and len(k):
                r = keyword_entity_r(s, k)
                if np.isfinite(r) and r < q.min_keyword_entity_r:
                    flag(c, t.id, "keyword_entity_disagreement", r, q.min_keyword_entity_r)
    if factors is not None:
        low = factors[factors.bridge_max < q.min_bridge_max]
        for r in low.itertuples(index=False):
            flag(r.country, r.topic, "bridge_low_precision", r.bridge_max, q.min_bridge_max)

    df = pd.DataFrame(rows, columns=["country", "topic", "flag", "value", "threshold", "details"])
    con.execute("DELETE FROM flags")
    if len(df):
        con.register("flags_df", df)
        con.execute(
            "INSERT INTO flags (country, topic, flag, value, threshold, details) "
            "SELECT * FROM flags_df"
        )
        con.unregister("flags_df")
    return df


def keyword_entity_r(entity: pd.DataFrame, keyword: pd.DataFrame) -> float:
    """Pearson r between the 52-week mean seasonal-index profiles of two aligned series."""
    pe = mean_profile(seasonal_index(entity["mean"].reset_index(drop=True)), entity["week"])
    pk = mean_profile(seasonal_index(keyword["value"].reset_index(drop=True)), keyword["week"])
    both = pd.concat([pe, pk], axis=1).dropna()
    if len(both) < 10 or both.std().min() == 0:
        return float("nan")
    return float(both.iloc[:, 0].corr(both.iloc[:, 1]))


def profile_reliability(values: pd.Series, weeks: pd.Series) -> float:
    """Split-half reliability of the 52-week mean profile (odd vs even ISO years).

    Pearson r between the two half-profiles, Spearman-Brown corrected to full length. A low
    value means the seasonal shape does not repeat across years, so no other series can be
    expected to correlate with it.
    """
    si = seasonal_index(values.reset_index(drop=True))
    w = pd.to_datetime(weeks.reset_index(drop=True))
    odd = (w.dt.isocalendar().year % 2 == 1).to_numpy()
    both = pd.concat(
        [mean_profile(si[odd], w[odd]), mean_profile(si[~odd], w[~odd])], axis=1
    ).dropna()
    if len(both) < 10 or both.std().min() == 0:
        return float("nan")
    r = float(both.iloc[:, 0].corr(both.iloc[:, 1]))
    return 2 * r / (1 + r) if r > 0 else r


def weekly_r(a: pd.Series, b: pd.Series) -> float:
    """Pearson r of the weekly seasonal indices of two aligned series, edge weeks excluded."""
    sa = seasonal_index(a.reset_index(drop=True))
    sb = seasonal_index(b.reset_index(drop=True))
    keep = ~edge_weeks(len(sa))
    return float(sa[keep].corr(sb[keep]))


def diagnose_keyword_entity(con: duckdb.DuckDBPyConnection, cfg: ProjectConfig) -> pd.DataFrame:
    """Classify each keyword-vs-entity comparison (diagnostic, does not change status).

    agree: r >= min_keyword_entity_r. weak_seasonality: r below it and at least one of the two
    profiles has split-half reliability < min_profile_reliability (low r is then expected).
    genuine_disagreement: r below it although both profiles are reliable. r_weekly (week-level
    correlation of the two seasonal indices, edge weeks excluded) is reported alongside.
    """
    q = cfg.settings.quality
    agg = con.execute("SELECT country, topic, week, mean FROM series_agg").df()
    compare = con.execute(
        "SELECT country, topic, week, avg(value) AS value FROM series "
        "WHERE kind = 'keyword_compare' GROUP BY ALL"
    ).df()
    family = {t.id: t.family for t in cfg.topics.enabled()}
    rows = []
    for (c, t), k in compare.groupby(["country", "topic"]):
        k = k.sort_values("week")
        e = agg[(agg.country == c) & (agg.topic == t)].sort_values("week")
        if len(e) != len(k) or not len(k):
            continue
        r = keyword_entity_r(e, k)
        rel_e = profile_reliability(e["mean"], e["week"])
        rel_k = profile_reliability(k["value"], k["week"])
        ceiling = np.sqrt(rel_e * rel_k) if rel_e > 0 and rel_k > 0 else float("nan")
        r_weekly = weekly_r(e["mean"], k["value"])
        if not np.isfinite(r):
            cls = "not_computable"
        elif r >= q.min_keyword_entity_r:
            cls = "agree"
        elif not (rel_e >= q.min_profile_reliability and rel_k >= q.min_profile_reliability):
            cls = "weak_seasonality"
        else:
            cls = "genuine_disagreement"
        rows.append([c, t, family.get(t), r, r_weekly, rel_e, rel_k, ceiling, cls])
    return pd.DataFrame(
        rows,
        columns=["country", "topic", "family", "r", "r_weekly", "rel_entity", "rel_keyword",
                 "ceiling", "diagnosis"],
    )  # fmt: skip


def series_status(cfg: ProjectConfig, flags: pd.DataFrame) -> pd.DataFrame:
    """green / amber / red per enabled country × topic, with the triggering flags."""
    out = []
    for c in cfg.countries.by_iso2():
        for t in cfg.topics.enabled():
            f = flags[(flags.country == c) & (flags.topic == t.id)]["flag"].tolist()
            red = [x for x in f if x in RED_FLAGS]
            amber = [x for x in f if x in AMBER_FLAGS]
            status = "red" if red else "amber" if amber else "green"
            out.append([c, t.id, t.family, status, ",".join(red + amber)])
    return pd.DataFrame(out, columns=["country", "topic", "family", "status", "reasons"])
