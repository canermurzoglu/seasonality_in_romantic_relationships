"""Robustness checks of the Phase 2 null result (post hoc).

A sensitivity by injection-recovery, B pooled family test, C household placebo null,
D event weeks. None of them changes the Gate 1 decision.
"""

from __future__ import annotations

import datetime as dt

import duckdb
import numpy as np
import pandas as pd

from cuffing.analysis import phase2, seasonality
from cuffing.config.models import ProjectConfig

INJECT_AMPLITUDES = (0.05, 0.10, 0.20, 0.30, 0.50)
INJECT_PEAK_WEEK = 2
HOUSEHOLD = {"toothbrush", "toilet_paper", "light_bulb", "battery", "scissors", "screwdriver",
             "plumber", "phone_charger"}  # fmt: skip
N_PERM = 10_000
SEED = 20261022


def _series(con: duckdb.DuckDBPyConnection) -> dict:
    agg = con.execute("SELECT country, topic, week, mean FROM series_agg ORDER BY week").df()
    return {k: g for k, g in agg.groupby(["country", "topic"])}


def injection(con: duckdb.DuckDBPyConnection, cfg: ProjectConfig) -> pd.DataFrame:
    """A: multiply relationship series by a winter-peaking factor; rerun the primary test."""
    base = con.execute("SELECT * FROM seasonality").df()
    groups = _series(con)
    rel_idx = base.index[base.family.isin(phase2.RELATIONSHIP)]
    rows = []
    for a in INJECT_AMPLITUDES:
        df = base.copy()
        for i in rel_idx:
            g = groups[(df.at[i, "country"], df.at[i, "topic"])]
            woy = seasonality.iso_weeks(list(g.week))
            v = g["mean"].to_numpy() * (1 + a * np.cos(2 * np.pi * (woy - INJECT_PEAK_WEEK) / 52))
            m, fit, _ = seasonality.series_metrics(v, list(g.week))
            df.at[i, "amplitude"] = m["amplitude"]
            df.at[i, "peak_week"] = m["peak_week"]
            df.at[i, "p_noise"] = seasonality.noise_test(np.log1p(v), fit.trend, seed=SEED + i)
        t = phase2.add_tests(df, cfg)
        g1 = phase2.gate(t)
        rel = t[t.family.isin(phase2.RELATIONSHIP)]
        rows.append({
            "a": a,
            "peak_to_trough": (1 + a) / (1 - a),
            "formation_sig_share": float(rel[rel.family == "formation"].sig.mean()),
            "dissolution_sig_share": float(rel[rel.family == "dissolution"].sig.mean()),
            "formation_countries": g1["families"]["formation"]["share"],
            "dissolution_countries": g1["families"]["dissolution"]["share"],
            "gate": g1["decision"],
        })  # fmt: skip
    return pd.DataFrame(rows)


def stratified_perm(
    values: pd.Series,
    labels: pd.Series,
    strata: pd.Series,
    target: str,
    reference: str,
    n: int = N_PERM,
    seed: int = SEED,
) -> tuple[float, float]:
    """Mean over strata of (mean target - mean reference); one-sided p by within-stratum
    label permutation. Returns (statistic, p)."""  # fmt: skip
    rng = np.random.default_rng(seed)
    parts = []
    for _, idx in strata.groupby(strata).groups.items():
        lab = labels.loc[idx].to_numpy()
        keep = np.isin(lab, [target, reference])
        if (lab[keep] == target).sum() == 0 or (lab[keep] == reference).sum() == 0:
            continue
        parts.append((values.loc[idx].to_numpy()[keep], lab[keep] == target))

    def stat(perm: bool) -> float:
        diffs = []
        for v, is_t in parts:
            t = rng.permutation(is_t) if perm else is_t
            diffs.append(v[t].mean() - v[~t].mean())
        return float(np.mean(diffs))

    obs = stat(False)
    null = np.array([stat(True) for _ in range(n)])
    return obs, float((1 + (null >= obs).sum()) / (n + 1))


def pooled(con: duckdb.DuckDBPyConnection, cfg: ProjectConfig) -> pd.DataFrame:
    """B: pooled family test on log amplitude and on log excess amplitude."""
    from cuffing.analysis import excess

    seas = con.execute("SELECT country, topic, family, amplitude FROM seasonality").df()
    exc = excess.run(con, cfg)["series"][["country", "topic", "excess_amp"]]
    seas = seas.merge(exc, on=["country", "topic"])
    rows = []
    for col, label in (("amplitude", "seasonal amplitude"), ("excess_amp", "excess amplitude")):
        for fam in phase2.RELATIONSHIP:
            t, p = stratified_perm(np.log(seas[col]), seas.family, seas.country, fam, "placebo")
            rows.append({"statistic": label, "family": fam, "ratio_vs_placebo": float(np.exp(t)),
                         "p_one_sided": p})  # fmt: skip
    return pd.DataFrame(rows)


def household_null(con: duckdb.DuckDBPyConnection, cfg: ProjectConfig) -> dict:
    """C: primary test and gate with household placebos only."""
    df = con.execute("SELECT * FROM seasonality").df()
    keep = (df.family != "placebo") | df.topic.isin(HOUSEHOLD)
    t = phase2.add_tests(df[keep].reset_index(drop=True), cfg)
    p = df[df.family == "placebo"]
    amp = {
        "household": float(p[p.topic.isin(HOUSEHOLD)].peak_trough_ratio.median()),
        "work_school_other": float(p[~p.topic.isin(HOUSEHOLD)].peak_trough_ratio.median()),
    }
    rel = t[t.family.isin(phase2.RELATIONSHIP)]
    return {"gate": phase2.gate(t), "n_sig": int(rel.sig.sum()), "n": len(rel),
            "placebo_ratio_median": amp}  # fmt: skip


EVENTS = {
    "valentines_day": (2, 14),
    "dia_dos_namorados": (6, 12),
    "christmas": (12, 25),
    "new_year": (1, 1),
}


def _week_of(d: dt.date) -> dt.date:
    return d - dt.timedelta(days=(d.weekday() + 1) % 7)  # Sunday-start week


def event_ratios(con: duckdb.DuckDBPyConnection) -> pd.DataFrame:
    """D: log((event week + 1) / (mean of weeks +-2..+-5 + 1)), averaged over years."""
    seas = con.execute("SELECT country, topic, family FROM seasonality").df()
    groups = _series(con)
    rows = []
    for r in seas.itertuples(index=False):
        g = groups[(r.country, r.topic)].set_index("week")["mean"]
        g.index = pd.to_datetime(g.index).date
        for ev, (m, d) in EVENTS.items():
            if (ev == "dia_dos_namorados") != (r.country == "BR") and ev in (
                "valentines_day",
                "dia_dos_namorados",
            ):
                continue  # Valentine's Day everywhere except BR; Dia dos Namorados only in BR
            vals = []
            for y in range(2021, 2027):
                w = _week_of(dt.date(y, m, d))
                around = [w + dt.timedelta(weeks=k) for k in (-5, -4, -3, -2, 2, 3, 4, 5)]
                if w not in g.index or not all(a in g.index for a in around):
                    continue
                vals.append(np.log((g[w] + 1) / (np.mean([g[a] for a in around]) + 1)))
            if vals:
                rows.append({"country": r.country, "topic": r.topic, "family": r.family,
                             "event": ev, "log_ratio": float(np.mean(vals)),
                             "years": len(vals)})  # fmt: skip
    return pd.DataFrame(rows)


def events(con: duckdb.DuckDBPyConnection) -> pd.DataFrame:
    er = event_ratios(con)
    rows = []
    for ev, g in er.groupby("event"):
        g = g.reset_index(drop=True)
        for fam in phase2.RELATIONSHIP:
            t, p = stratified_perm(g.log_ratio, g.family, g.country, fam, "placebo")
            f = g[g.family == fam]
            rows.append({"event": ev, "family": fam, "excess_vs_placebo_pct": 100 * np.expm1(t),
                         "family_median_pct": 100 * np.expm1(f.log_ratio.median()),
                         "placebo_median_pct": 100 * np.expm1(
                             g[g.family == "placebo"].log_ratio.median()),
                         "p_one_sided": p, "series": len(f)})  # fmt: skip
    return pd.DataFrame(rows)


def debiased_amplitude(con: duckdb.DuckDBPyConnection, n_perm: int = 999) -> pd.DataFrame:
    """B2: range of the 5-year mean profile of (log value - trend) minus its noise expectation.

    The noise expectation is the mean range when each 52-week year is circularly shifted by an
    independent random offset (same permutation scheme as the noise guard).
    """
    seas = con.execute("SELECT country, topic, family FROM seasonality").df()
    comp = con.execute(
        "SELECT c.country, c.topic, c.week, c.trend, a.mean FROM stl_components c "
        "JOIN series_agg a USING (country, topic, week) ORDER BY c.week"
    ).df()
    groups = {k: g for k, g in comp.groupby(["country", "topic"])}
    rng = np.random.default_rng(SEED)
    rows = []
    for r in seas.itertuples(index=False):
        g = groups[(r.country, r.topic)]
        yd = (np.log1p(g["mean"].to_numpy()) - g.trend.to_numpy()).reshape(5, 52)
        obs = float(np.ptp(yd.mean(axis=0)))
        shifts = rng.integers(0, 52, size=(n_perm, 5))
        idx = (np.arange(52)[None, None, :] + shifts[:, :, None]) % 52
        perm = np.take_along_axis(np.broadcast_to(yd, (n_perm, 5, 52)), idx, axis=2)
        e0 = float(np.ptp(perm.mean(axis=1), axis=1).mean())
        rows.append({"country": r.country, "topic": r.topic, "family": r.family,
                     "amp_obs": obs, "amp_noise": e0, "amp_debiased": obs - e0})  # fmt: skip
    return pd.DataFrame(rows)


def event_country_signs(con: duckdb.DuckDBPyConnection) -> pd.DataFrame:
    """D (country level): per event and family, countries whose family mean exceeds placebos."""
    from scipy.stats import binomtest

    er = event_ratios(con)
    rows = []
    for (ev, c), g in er.groupby(["event", "country"]):
        pl = g[g.family == "placebo"].log_ratio.mean()
        for fam in phase2.RELATIONSHIP:
            f = g[g.family == fam].log_ratio
            if len(f):
                rows.append({"event": ev, "country": c, "family": fam,
                             "diff_pct": 100 * np.expm1(f.mean() - pl)})  # fmt: skip
    d = pd.DataFrame(rows)
    out = []
    for (ev, fam), g in d.groupby(["event", "family"]):
        k, n = int((g.diff_pct > 0).sum()), len(g)
        out.append({"event": ev, "family": fam, "countries_above": k, "countries": n,
                    "sign_test_p": binomtest(k, n, 0.5, alternative="greater").pvalue,
                    "median_pct": g.diff_pct.median()})  # fmt: skip
    return pd.DataFrame(out), d
