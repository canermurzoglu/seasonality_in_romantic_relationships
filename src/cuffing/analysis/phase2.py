"""Phase 2 pipeline: metrics for all usable series, placebo tests, control checks and Gate 1.

Every threshold below is fixed in docs/preregistration.md (pre-registration, commit 5f65c77;
amendment 1, commit 494e689: primary test = log amplitude vs placebo null + year-shift noise
guard; the F_s test is kept as secondary, columns *_fs).
"""

from __future__ import annotations

from concurrent.futures import ProcessPoolExecutor

import duckdb
import numpy as np
import pandas as pd

from cuffing.analysis import circular, null, seasonality
from cuffing.config.models import ProjectConfig
from cuffing.ingest.quality import series_status

RELATIONSHIP = ("formation", "dissolution")
CONTROLS = ("control_climate", "control_calendar")
SCHOOL_PLACEBOS = {"dictionary", "calculator"}  # sensitivity S1
LOW_SHARE = ("TR", "JP")  # sensitivity S2
METRIC_COLUMNS = [
    "country", "topic", "family", "fs", "fs_lo", "fs_hi", "peak_week", "trough_week",
    "amplitude", "peak_trough_ratio", "ls_period", "ls_label", "p_noise",
]  # fmt: skip
NORTH = ("DE", "NL", "GB", "US", "PL", "TR", "EG", "JP")
SOUTH = ("BR", "AR", "AU", "ZA")
TROPICAL = ("IN", "ID")
ALPHA = 0.05
GATE_SHARE = 0.60
FLIP_MIN, NOFLIP_MAX, CHECK_SHARE = 18, 8, 2 / 3


def usable_series(con: duckdb.DuckDBPyConnection, cfg: ProjectConfig) -> pd.DataFrame:
    flags = con.execute("SELECT country, topic, flag, value, threshold, details FROM flags").df()
    status = series_status(cfg, flags)
    return status[status.status.isin(["green", "amber"])].reset_index(drop=True)


def compute_metrics(
    con: duckdb.DuckDBPyConnection,
    cfg: ProjectConfig,
    b: int = seasonality.BOOT_B,
    workers: int = 1,
    progress=None,
) -> pd.DataFrame:
    """B2 metrics for every usable series; bootstrap CI for relationship and control series.

    Writes tables seasonality, seasonal_profile and stl_components. Returns the metrics frame.
    """
    usable = usable_series(con, cfg).sort_values(["country", "topic"]).reset_index(drop=True)
    agg = con.execute("SELECT country, topic, week, mean FROM series_agg ORDER BY week").df()
    groups = {k: g for k, g in agg.groupby(["country", "topic"])}
    rows, profiles, comps, boot_jobs = [], [], [], []
    for i, u in enumerate(usable.itertuples(index=False)):
        g = groups[(u.country, u.topic)]
        weeks = list(g.week)
        m, fit, prof = seasonality.series_metrics(g["mean"].to_numpy(), weeks)
        m["p_noise"] = seasonality.noise_test(
            np.log1p(g["mean"].to_numpy()), fit.trend, seed=seasonality.BOOT_SEED + i
        )
        rows.append({"country": u.country, "topic": u.topic, "family": u.family, **m})
        profiles.append(
            pd.DataFrame({"country": u.country, "topic": u.topic, "iso_week": prof.index,
                          "value": prof.to_numpy()})
        )  # fmt: skip
        comps.append(
            pd.DataFrame({"country": u.country, "topic": u.topic, "week": weeks,
                          "trend": fit.trend, "seasonal": fit.seasonal, "resid": fit.resid})
        )  # fmt: skip
        if u.family in RELATIONSHIP + CONTROLS and b > 0:
            boot_jobs.append((len(rows) - 1, (g["mean"].to_numpy(), b, seasonality.BOOT_SEED + i)))
    df = pd.DataFrame(rows)
    df["fs_lo"], df["fs_hi"] = np.nan, np.nan
    if boot_jobs:
        idx = [j[0] for j in boot_jobs]
        args = [j[1] for j in boot_jobs]
        if workers > 1:
            with ProcessPoolExecutor(max_workers=workers) as pool:
                cis = []
                for k, ci in enumerate(pool.map(seasonality.bootstrap_ci, args, chunksize=2)):
                    cis.append(ci)
                    if progress:
                        progress(k + 1, len(args))
        else:
            cis = [seasonality.bootstrap_ci(a) for a in args]
        df.loc[idx, "fs_lo"] = [c[0] for c in cis]
        df.loc[idx, "fs_hi"] = [c[1] for c in cis]
    df = add_tests(df, cfg)
    _store(con, "seasonality", df)
    _store(con, "seasonal_profile", pd.concat(profiles, ignore_index=True))
    _store(con, "stl_components", pd.concat(comps, ignore_index=True))
    return df


def _bh_by_family(df: pd.DataFrame, p: pd.Series) -> pd.Series:
    q = pd.Series(np.nan, index=df.index)
    for fams in (RELATIONSHIP, CONTROLS):
        sel = df.family.isin(fams)
        q[sel] = null.bh(p[sel])
    return q


def _placebo_test(df: pd.DataFrame, stat: str, placebos: set[str], pset: set[str]):
    """Pooled placebo-null test of column `stat` (B3 steps 1-5); placebos outside pset dropped."""
    sub = df[~df.topic.isin(placebos - pset)]
    z, nl = null.placebo_z(sub[["country", "topic"]].assign(fs=sub[stat]), pset)
    z = z.reindex(df.index)
    p = null.empirical_p(z, nl)
    p[df.topic.isin(placebos)] = np.nan  # placebos are the null
    return z, p, _bh_by_family(df, p), len(nl)


def add_tests(df: pd.DataFrame, cfg: ProjectConfig) -> pd.DataFrame:
    """Primary (amendment 1) and secondary (F_s, B3) tests, primary null and sensitivity S1."""
    placebos = {t.id for t in cfg.topics.enabled("placebo")}
    df = df[[c for c in METRIC_COLUMNS if c in df.columns]].copy()
    df["log_amplitude"] = np.log(df.amplitude)
    p_noise = df.p_noise.where(~df.topic.isin(placebos))
    df["q_noise"] = _bh_by_family(df, p_noise)
    for suffix, pset in (("", placebos), ("_s1", placebos - SCHOOL_PLACEBOS)):
        z, p, q, n = _placebo_test(df, "log_amplitude", placebos, pset)
        df[f"z{suffix}"], df[f"p{suffix}"], df[f"q{suffix}"], df[f"n_null{suffix}"] = z, p, q, n
        df[f"sig{suffix}"] = (q <= ALPHA) & (df.q_noise <= ALPHA)
        z, p, q, n = _placebo_test(df, "fs", placebos, pset)
        df[f"z_fs{suffix}"], df[f"p_fs{suffix}"], df[f"q_fs{suffix}"] = z, p, q
        df[f"n_null_fs{suffix}"] = n
        df[f"sig_fs{suffix}"] = q <= ALPHA
    p95 = null.placebo_p95(df, placebos)
    df["placebo_p95"] = df.country.map(p95)
    df["above_p95"] = df.fs > df.placebo_p95
    amp95 = null.placebo_p95(df.assign(fs=df.amplitude), placebos)
    df["amp_placebo_p95"] = df.country.map(amp95)
    df["amp_above_p95"] = df.amplitude > df.amp_placebo_p95
    return df


def gate(df: pd.DataFrame, sig: str = "sig", exclude: tuple[str, ...] = ()) -> dict:
    """Gate 1 (B7): per family, share of countries with >= 1 significant usable topic."""
    d = df[df.family.isin(RELATIONSHIP) & ~df.country.isin(exclude)]
    out = {"families": {}}
    for fam in RELATIONSHIP:
        f = d[d.family == fam]
        by_c = f.groupby("country")[sig].any()
        share = float(by_c.mean()) if len(by_c) else 0.0
        out["families"][fam] = {
            "countries": len(by_c),
            "passed": sorted(by_c[by_c].index),
            "failed": sorted(by_c[~by_c].index),
            "share": share,
            "pass": share >= GATE_SHARE,
        }
    n_pass = sum(v["pass"] for v in out["families"].values())
    out["decision"] = {2: "PASS", 1: "PARTIAL", 0: "FAIL"}[n_pass]
    return out


def gate_s2(df: pd.DataFrame, cfg: ProjectConfig) -> dict:
    """Sensitivity S2: tests and gate without TR and JP (BH over the remaining series)."""
    sub = df[~df.country.isin(LOW_SHARE)].reset_index(drop=True)
    return gate(add_tests(sub, cfg))


def control_checks(df: pd.DataFrame) -> dict:
    """C1-C4 (B4)."""
    out = {}
    for name, fam in (("C1", "control_climate"), ("C2", "control_calendar")):
        f = df[df.family == fam]
        share = float(f.sig.mean())
        out[name] = {"family": fam, "n": len(f), "share_sig": share, "pass": share > 0.5}
    for name, fam, flip in (("C3", "control_climate", True), ("C4", "control_calendar", False)):
        rows = []
        for topic, g in df[df.family == fam].groupby("topic"):
            n, s = g[g.country.isin(NORTH)], g[g.country.isin(SOUTH)]
            if len(n) < 3 or len(s) < 3:
                rows.append({"topic": topic, "evaluable": False})
                continue
            wn = circular.circular_summary(n.peak_week)["mean_week"]
            ws = circular.circular_summary(s.peak_week)["mean_week"]
            delta = circular.week_distance(wn, ws)
            ok = delta >= FLIP_MIN if flip else delta <= NOFLIP_MAX
            rows.append(
                {"topic": topic, "evaluable": True, "north_week": wn, "south_week": ws,
                 "delta": delta, "ok": ok, "n_north": len(n), "n_south": len(s)}
            )  # fmt: skip
        t = pd.DataFrame(rows)
        ev = t[t.evaluable]
        share = float(ev.ok.mean()) if len(ev) else 0.0
        out[name] = {"family": fam, "table": t, "share_ok": share, "pass": share >= CHECK_SHARE}
    out["all_pass"] = all(out[k]["pass"] for k in ("C1", "C2", "C3", "C4"))
    return out


def circular_table(df: pd.DataFrame) -> pd.DataFrame:
    """B5: per family x group x subset (all usable / significant)."""
    groups = {"N": NORTH, "S": SOUTH, "tropical": TROPICAL, "all": tuple(df.country.unique())}
    rows = []
    for fam in RELATIONSHIP + CONTROLS:
        for gname, members in groups.items():
            for subset in ("all", "significant"):
                f = df[(df.family == fam) & df.country.isin(members)]
                if subset == "significant":
                    f = f[f.sig]
                rows.append({"family": fam, "group": gname, "subset": subset,
                             **circular.circular_summary(f.peak_week)})  # fmt: skip
    return pd.DataFrame(rows)


def xcorr_table(df: pd.DataFrame, profiles: pd.DataFrame) -> pd.DataFrame:
    """B6: formation vs dissolution composite profiles per country and pooled."""
    use = df[df.family.isin(RELATIONSHIP)][["country", "topic", "family"]]
    p = profiles.merge(use, on=["country", "topic"])
    comp = {}
    for (c, fam), g in p.groupby(["country", "family"]):
        wide = g.pivot(index="iso_week", columns="topic", values="value").sort_index()
        comp[(c, fam)] = wide.apply(circular.zscore).mean(axis=1).to_numpy()
    rows = []
    countries = sorted({c for c, _ in comp})
    pooled = {fam: [] for fam in RELATIONSHIP}
    for c in countries:
        if (c, "formation") not in comp or (c, "dissolution") not in comp:
            continue
        a, b = comp[(c, "formation")], comp[(c, "dissolution")]
        pooled["formation"].append(a)
        pooled["dissolution"].append(b)
        xc = circular.circular_xcorr(a, b)
        rows.append({"country": c, "max_r": xc.max(), "lag": int(xc.idxmax()), "r_lag0": xc[0]})
    a, b = np.mean(pooled["formation"], axis=0), np.mean(pooled["dissolution"], axis=0)
    xc = circular.circular_xcorr(a, b)
    rows.append({"country": "pooled", "max_r": xc.max(), "lag": int(xc.idxmax()), "r_lag0": xc[0]})
    return pd.DataFrame(rows)


def _store(con: duckdb.DuckDBPyConnection, table: str, df: pd.DataFrame) -> None:
    cols = [r[0] for r in con.execute(f"DESCRIBE {table}").fetchall()]
    con.execute(f"DELETE FROM {table}")
    keep = [c for c in cols if c in df.columns]
    con.register("tmp_df", df[keep])
    con.execute(f"INSERT INTO {table} ({', '.join(keep)}) SELECT * FROM tmp_df")
    con.unregister("tmp_df")
