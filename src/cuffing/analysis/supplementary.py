"""Supplementary analysis: one extra topic with the Phase 2 methods (post hoc).

The topic (settings.supplementary) is pulled like a primary series (one topic per request,
frozen window), at most one pull per day, and stored append-only in raw_pulls without a
pull_plan entry, so it never enters the Phase 1 or Phase 2 tables. It is then tested against
the stored placebo results exactly as in Phase 2 (amplitude + noise guard, F_s), and with the
excess-shape and event-week methods of the post-hoc analyses. Benjamini-Hochberg runs over this
topic's countries only.
"""

from __future__ import annotations

import datetime as dt
import json

import duckdb
import numpy as np
import pandas as pd
from scipy.stats import binomtest, norm

from cuffing.analysis import circular, excess, null, phase2, robustness, seasonality
from cuffing.config.models import ProjectConfig
from cuffing.db.connection import insert_raw_pull
from cuffing.ingest.backends.official import parse_graph
from cuffing.ingest.trends_client import TrendsClient

# One-off burst found on inspection of the data (not seasonal): simultaneous in most countries.
BURST = (dt.date(2022, 1, 23), dt.date(2022, 2, 27))


def stored_pulls(con: duckdb.DuckDBPyConnection, cfg: ProjectConfig) -> pd.DataFrame:
    """Stored graph pulls of the supplementary topic: country, repeat, pulled_at (local), payload.

    Identified by their request parameters (method, entity, window), not by a plan entry.
    """
    s = cfg.settings.supplementary
    start, end = cfg.settings.window.request_months()
    rows = con.execute(
        "SELECT params, repeat_index, epoch(pulled_at), payload FROM raw_pulls WHERE params LIKE ?",
        [f"%{s.entity_mid}%"],
    ).fetchall()
    out = []
    for params, r, ts, payload in rows:
        p = json.loads(params)
        key = (p.get("method"), p.get("terms"), p.get("restrictions.startDate"),
               p.get("restrictions.endDate"))  # fmt: skip
        if key == ("graph", [s.entity_mid], start, end):
            out.append(
                {
                    "country": p["restrictions.geo"],
                    "repeat": r,
                    "pulled_at": dt.datetime.fromtimestamp(ts),
                    "payload": payload,
                }
            )
    return pd.DataFrame(out, columns=["country", "repeat", "pulled_at", "payload"])


def pull(con: duckdb.DuckDBPyConnection, cfg: ProjectConfig, client: TrendsClient) -> list[str]:
    """Next pull per country, at most one per local day (same-day requests are cached)."""
    s = cfg.settings.supplementary
    start, end = cfg.settings.window.request_months()
    weeks = set(cfg.settings.window.weeks())
    stored = stored_pulls(con, cfg)
    today = dt.date.today()
    log = []
    for c in cfg.countries.countries:
        mine = stored[stored.country == c.iso2]
        if len(mine) >= s.max_pulls or today in {ts.date() for ts in mine.pulled_at}:
            log.append(f"{c.iso2}: {len(mine)} pulls, none due today")
            continue
        r = len(mine)
        res = client.interest_over_time([s.entity_mid], c.iso2, start, end)
        n = int(res.frame.week.isin(weeks).sum())
        if n != len(weeks):
            raise ValueError(f"{c.iso2}: {n} of {len(weeks)} window weeks returned")
        insert_raw_pull(con, backend=client.name, params=res.params, repeat_index=r,
                        payload=res.payload)  # fmt: skip
        log.append(f"{c.iso2}: pull {r + 1} stored")
    return log


def load_series(con: duckdb.DuckDBPyConnection, cfg: ProjectConfig) -> pd.DataFrame:
    """country, week, mean, cv, n_pulls over the stored pulls of the supplementary topic."""
    s = cfg.settings.supplementary
    stored = stored_pulls(con, cfg)
    if stored.empty:
        raise ValueError("no supplementary pulls stored; run `cuffing supplementary-pull`")
    weeks = set(cfg.settings.window.weeks())
    frames = []
    for row in stored.itertuples(index=False):
        f = parse_graph(json.loads(row.payload), [s.entity_mid])
        f["week"] = pd.to_datetime(f.week).dt.date
        frames.append(f[f.week.isin(weeks)].assign(country=row.country, repeat=row.repeat))
    df = pd.concat(frames)
    out = df.groupby(["country", "week"]).value.agg(["mean", "std", "count"]).reset_index()
    out["cv"] = (out["std"] / out["mean"]).where(out["mean"] > 0)
    return out.rename(columns={"count": "n_pulls"}).drop(columns="std")


def event_ratio(s: pd.Series, month: int, day: int, skip_burst: bool = False) -> float | None:
    """Mean over years of log((event week + 1) / (mean of weeks +-2..+-5 + 1)) (check D)."""
    vals = []
    for y in range(2021, 2027):
        w = robustness._week_of(dt.date(y, month, day))
        around = [w + dt.timedelta(weeks=k) for k in (-5, -4, -3, -2, 2, 3, 4, 5)]
        if skip_burst and any(BURST[0] <= x <= BURST[1] for x in [w, *around]):
            continue
        if w in s.index and all(a in s.index for a in around):
            vals.append(np.log((s[w] + 1) / (np.mean([s[a] for a in around]) + 1)))
    return float(np.mean(vals)) if vals else None


def _sign_summary(d: pd.DataFrame) -> pd.DataFrame:
    rows = []
    for e, g in d.groupby("event"):
        k, n = int((g.vs_placebo_pct > 0).sum()), len(g)
        rows.append({"event": e, "countries_above": k, "countries": n,
                     "sign_test_p": binomtest(k, n, 0.5, alternative="greater").pvalue,
                     "median_vs_placebo_pct": g.vs_placebo_pct.median()})  # fmt: skip
    return pd.DataFrame(rows)


def _gate(sig: pd.Series) -> dict:
    share = float(sig.mean())
    return {"n": int(sig.sum()), "of": len(sig), "share": share,
            "decision": "PASS" if share >= phase2.GATE_SHARE else "FAIL"}  # fmt: skip


def run(con: duckdb.DuckDBPyConnection, cfg: ProjectConfig) -> dict:
    s = cfg.settings.supplementary
    q = cfg.settings.quality
    placebos = {t.id for t in cfg.topics.enabled("placebo")}
    seas = con.execute("SELECT * FROM seasonality").df()
    pl_seas = seas[seas.topic.isin(placebos)]
    prof_db = con.execute("SELECT country, topic, iso_week, value FROM seasonal_profile").df()
    pl_prof = prof_db[prof_db.topic.isin(placebos)]
    series = load_series(con, cfg)
    countries = [c.iso2 for c in cfg.countries.countries]
    group = {c: "N" if c in phase2.NORTH else "S" if c in phase2.SOUTH else "tropical"
             for c in countries}  # fmt: skip

    # Phase 2 metrics, quality rules and the noise guard
    rows, profiles, fits = [], {}, {}
    for i, c in enumerate(countries):
        g = series[series.country == c].sort_values("week")
        v, weeks = g["mean"].to_numpy(float), list(g.week)
        m, fit, prof = seasonality.series_metrics(v, weeks)
        profiles[c], fits[c] = prof, (fit, weeks, v)
        mean_cv = float(g.cv.mean()) if g.n_pulls.max() > 1 else np.nan
        rows.append({
            "country": c, "group": group[c], **m,
            "p_noise": seasonality.noise_test(
                np.log1p(v), fit.trend, seed=seasonality.BOOT_SEED + i
            ),
            "n_pulls": int(g.n_pulls.min()), "zero_share": float((v == 0).mean()),
            "distinct": int(len(np.unique(v))), "mean_cv": mean_cv,
        })  # fmt: skip
    df = pd.DataFrame(rows)
    df["usable"] = (
        (df.zero_share <= q.max_zero_share)
        & (df.distinct >= q.min_distinct_values)
        & ~(df.mean_cv > q.max_mean_cv)
    )
    df["log_amplitude"] = np.log(df.amplitude)

    def placebo_test(stat: pd.Series, col: str) -> tuple[pd.Series, pd.Series, pd.Series]:
        pl = pl_seas[["country", "topic", col]].rename(columns={col: "fs"})
        frame = pd.concat([pl, pd.DataFrame({"country": df.country, "topic": s.topic, "fs": stat})],
                          ignore_index=True)  # fmt: skip
        z, nl = null.placebo_z(frame, placebos)
        z = z.iloc[len(pl) :].reset_index(drop=True)
        return z, null.empirical_p(z, nl), pd.Series(norm.sf((z - nl.mean()) / nl.std(ddof=1)))

    a = phase2.ALPHA
    df["z"], df["p"], df["p_param"] = placebo_test(df.log_amplitude, "log_amplitude")
    df["q"], df["q_param"], df["q_noise"] = null.bh(df.p), null.bh(df.p_param), null.bh(df.p_noise)
    df["sig"] = (df.q <= a) & (df.q_noise <= a) & df.usable
    df["sig_param"] = (df.q_param <= a) & (df.q_noise <= a) & df.usable
    df["z_fs"], df["p_fs"], _ = placebo_test(df.fs, "fs")
    df["q_fs"] = null.bh(df.p_fs)
    df["sig_fs"] = (df.q_fs <= a) & df.usable

    # Excess shape beyond the country's placebo profile
    sp = pd.concat(
        [
            pd.DataFrame(
                {"country": c, "topic": s.topic, "iso_week": p.index, "value": p.to_numpy()}
            )
            for c, p in profiles.items()
        ]
    )
    exc, bases = excess.excess_profiles(pd.concat([pl_prof, sp], ignore_index=True), placebos)
    ea = exc.groupby(["country", "topic"]).excess.agg(lambda x: x.max() - x.min()).reset_index()
    frame = ea.assign(fs=np.log(ea.excess))[["country", "topic", "fs"]]
    ze, nle = null.placebo_z(frame, placebos)
    own = frame.topic == s.topic
    df["z_excess"] = ze[own].set_axis(frame.country[own]).reindex(df.country).to_numpy()
    df["p_excess"] = norm.sf((df.z_excess - nle.mean()) / nle.std(ddof=1))
    p_nx = []
    for i, c in enumerate(df.country):
        fit, weeks, v = fits[c]
        gen = bases[(c, s.topic)].reindex(seasonality.iso_weeks(weeks)).to_numpy()
        p_nx.append(seasonality.noise_test(np.log1p(v) - gen, fit.trend,
                                           seed=seasonality.BOOT_SEED + i))  # fmt: skip
    df["p_noise_excess"] = p_nx
    df["q_excess"], df["q_noise_excess"] = null.bh(df.p_excess), null.bh(df.p_noise_excess)
    df["sig_excess"] = (df.q_excess <= a) & (df.q_noise_excess <= a) & df.usable

    # Timing
    circ = pd.DataFrame([{"group": g, **circular.circular_summary(df[df.group == g].peak_week)}
                         for g in ("N", "S", "tropical")])  # fmt: skip
    mw = circ.set_index("group").mean_week
    delta_ns = circular.week_distance(mw["N"], mw["S"])

    # Event weeks vs placebos (as check D), and without the one-off burst
    agg = con.execute("SELECT country, topic, week, mean FROM series_agg").df()
    agg["week"] = pd.to_datetime(agg.week).dt.date
    usable_pl = set(map(tuple, pl_seas[["country", "topic"]].to_numpy()))
    pl_series = {k: g.set_index("week")["mean"] for k, g in agg.groupby(["country", "topic"])
                 if k in usable_pl}  # fmt: skip
    ev = []
    for skip in (False, True):
        for name, (mo, d) in robustness.EVENTS.items():
            for c in countries:
                if name in ("valentines_day", "dia_dos_namorados") and (
                    (name == "dia_dos_namorados") != (c == "BR")
                ):
                    continue
                own_s = series[series.country == c].set_index("week")["mean"]
                lr = event_ratio(own_s, mo, d, skip)
                pl = [event_ratio(ps, mo, d, skip) for (pc, _), ps in pl_series.items() if pc == c]
                pl = [x for x in pl if x is not None]
                if lr is not None and pl:
                    ev.append({"burst_excluded": skip, "event": name, "country": c,
                               "topic_pct": 100 * np.expm1(lr),
                               "vs_placebo_pct": 100 * np.expm1(lr - np.mean(pl))})  # fmt: skip
    ev = pd.DataFrame(ev)

    burst = []
    for c in countries:
        g = series[series.country == c].set_index("week")["mean"]
        inb = np.array([BURST[0] <= w <= BURST[1] for w in g.index])
        burst.append({"country": c, "burst_vs_median": g[inb].mean() / g[~inb].median()})

    context = (
        seas.groupby("family")
        .agg(
            series=("topic", "size"),
            median_ratio=("peak_trough_ratio", "median"),
            median_z=("z", "median"),
        )  # fmt: skip
        .reindex(["control_climate", "control_calendar", "formation", "dissolution", "placebo"])
    )
    context.loc[s.topic] = [len(df), df.peak_trough_ratio.median(), df.z.median()]
    return {
        "series": df,
        "profiles": profiles,
        "placebo_profiles": pl_prof,
        "placebo_z": pl_seas.z.dropna(),
        "gates": {
            "primary": _gate(df.sig),
            "parametric": _gate(df.sig_param),
            "fs": _gate(df.sig_fs),
            "excess": _gate(df.sig_excess),
        },  # fmt: skip
        "circular": circ,
        "delta_ns": delta_ns,
        "events": ev,
        "events_summary": _sign_summary(ev[~ev.burst_excluded]),
        "events_summary_no_burst": _sign_summary(ev[ev.burst_excluded]),
        "burst": pd.DataFrame(burst),
        "context": context,
        "family_z": seas.groupby("family").z.median(),
    }
