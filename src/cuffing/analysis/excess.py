"""Exploratory: seasonal shape beyond the generic search rhythm.

Plan: docs/preregistration.md, part 3.1. Post hoc; does not change Gate 1.
"""

from __future__ import annotations

import duckdb
import numpy as np
import pandas as pd
from scipy.stats import norm

from cuffing.analysis import null, phase2, seasonality
from cuffing.analysis.circular import circular_summary
from cuffing.config.models import ProjectConfig


def excess_profiles(prof: pd.DataFrame, placebos: set[str]) -> tuple[pd.DataFrame, dict]:
    """Excess profile per series: profile minus the country's mean placebo profile (steps 1-2).

    prof: country, topic, iso_week, value. Placebos get a leave-one-out generic profile.
    Returns (excess long frame, {(country, topic): generic profile used for that series}).
    """
    wide = prof.pivot_table(index="iso_week", columns=["country", "topic"], values="value")
    out, bases = [], {}
    for c in wide.columns.get_level_values(0).unique():
        w = wide[c]
        pcols = [t for t in w.columns if t in placebos]
        g = w[pcols].mean(axis=1)
        for t in w.columns:
            base = w[[p for p in pcols if p != t]].mean(axis=1) if t in placebos else g
            bases[(c, t)] = base
            e = w[t] - base
            out.append(pd.DataFrame({"country": c, "topic": t, "iso_week": w.index,
                                     "excess": e.to_numpy()}))  # fmt: skip
    return pd.concat(out, ignore_index=True), bases


def noise_guard_excess(
    con: duckdb.DuckDBPyConnection, bases: dict, keys: pd.DataFrame
) -> pd.Series:
    """Step 5: year-shift test on log(1+value) - trend - generic profile (by ISO week)."""
    comp = con.execute(
        "SELECT c.country, c.topic, c.week, c.trend, a.mean FROM stl_components c "
        "JOIN series_agg a USING (country, topic, week) ORDER BY c.week"
    ).df()
    groups = {k: g for k, g in comp.groupby(["country", "topic"])}
    p = []
    for i, r in enumerate(keys.itertuples(index=False)):
        g = groups[(r.country, r.topic)]
        woy = seasonality.iso_weeks(list(g.week))
        gen = bases[(r.country, r.topic)].reindex(woy).to_numpy()
        y = np.log1p(g["mean"].to_numpy()) - gen
        p.append(seasonality.noise_test(y, g.trend.to_numpy(), seed=seasonality.BOOT_SEED + i))
    return pd.Series(p, index=keys.index)


def run(con: duckdb.DuckDBPyConnection, cfg: ProjectConfig) -> dict:
    placebos = {t.id for t in cfg.topics.enabled("placebo")}
    seas = con.execute("SELECT country, topic, family FROM seasonality").df()
    prof = con.execute("SELECT country, topic, iso_week, value FROM seasonal_profile").df()
    exc, bases = excess_profiles(prof, placebos)
    stats = (
        exc.groupby(["country", "topic"])
        .agg(
            excess_amp=("excess", lambda s: s.max() - s.min()),
            excess_peak=("excess", lambda s: int(exc.loc[s.idxmax(), "iso_week"])),
            excess_trough=("excess", lambda s: int(exc.loc[s.idxmin(), "iso_week"])),
        )
        .reset_index()
    )
    wk = exc[exc.iso_week.isin([52, 1])].groupby(["country", "topic"]).excess.mean()
    stats["excess_wk52_1"] = stats.set_index(["country", "topic"]).index.map(wk)
    corr = {}
    for (c, t), g in prof.groupby(["country", "topic"]):
        gen = bases[(c, t)].reindex(g.iso_week).to_numpy()  # leave-one-out for placebos
        corr[(c, t)] = float(np.corrcoef(g.value.to_numpy(), gen)[0, 1])
    stats["r_generic"] = stats.set_index(["country", "topic"]).index.map(corr)
    df = seas.merge(stats, on=["country", "topic"]).reset_index(drop=True)
    df["log_excess_amp"] = np.log(df.excess_amp)

    z, nl = null.placebo_z(df[["country", "topic"]].assign(fs=df.log_excess_amp), placebos)
    df["z"] = z
    df["p_emp"] = null.empirical_p(z, nl)
    df["p"] = norm.sf((z - nl.mean()) / nl.std(ddof=1))
    df.loc[df.topic.isin(placebos), ["p", "p_emp"]] = np.nan
    df["p_noise_all"] = noise_guard_excess(con, bases, df[["country", "topic"]])  # descriptive
    df["p_noise"] = df.p_noise_all.where(~df.topic.isin(placebos))
    df["q"] = phase2._bh_by_family(df, df.p)
    df["q_emp"] = phase2._bh_by_family(df, df.p_emp)
    df["q_noise"] = phase2._bh_by_family(df, df.p_noise)
    df["sig"] = (df.q <= phase2.ALPHA) & (df.q_noise <= phase2.ALPHA)
    df["sig_emp"] = (df.q_emp <= phase2.ALPHA) & (df.q_noise <= phase2.ALPHA)

    controls = {}
    for fam in phase2.CONTROLS:
        f = df[df.family == fam]
        controls[fam] = {"n": len(f), "share": float(f.sig.mean()), "pass": f.sig.mean() > 0.5}
    groups = {"N": phase2.NORTH, "S": phase2.SOUTH, "tropical": phase2.TROPICAL,
              "all": tuple(df.country.unique())}  # fmt: skip
    circ = []
    for fam in phase2.RELATIONSHIP + phase2.CONTROLS:
        for gname, members in groups.items():
            for subset in ("all", "significant"):
                f = df[(df.family == fam) & df.country.isin(members)]
                if subset == "significant":
                    f = f[f.sig]
                circ.append({"family": fam, "group": gname, "subset": subset,
                             **circular_summary(f.excess_peak)})  # fmt: skip
    return {
        "series": df,
        "null_size": len(nl),
        "controls": controls,
        "gate": phase2.gate(df),
        "gate_emp": phase2.gate(df, "sig_emp"),
        "circular": pd.DataFrame(circ),
        "bases": bases,
        "excess": exc,
    }
