"""Phase 1 tables (written to results/phase_1_tables.md)."""

from __future__ import annotations

import json
from collections import Counter
from pathlib import Path

import duckdb
import numpy as np
import pandas as pd

from cuffing.config.models import ProjectConfig
from cuffing.ingest.aggregate import seasonal_strength
from cuffing.ingest.quality import diagnose_keyword_entity, series_status

SYMBOL = {"green": "🟢", "amber": "🟡", "red": "🔴"}


def md_table(df: pd.DataFrame, index: bool = False) -> str:
    """Minimal GitHub-flavoured markdown table (avoids a tabulate dependency)."""
    if index:
        df = df.reset_index()
    fmt = lambda v: f"{v:.3g}" if isinstance(v, float) else str(v)  # noqa: E731
    head = "| " + " | ".join(map(str, df.columns)) + " |"
    sep = "|" + "---|" * len(df.columns)
    body = ["| " + " | ".join(fmt(v) for v in row) + " |" for row in df.itertuples(index=False)]
    return "\n".join([head, sep, *body])


def repeat_test(con: duckdb.DuckDBPyConnection) -> pd.DataFrame:
    """Day-0 primary vs repeat pulls of the same request: weeks that differ, max |diff|."""
    df = con.execute(
        "SELECT s.country, s.topic, s.week, s.value, r.repeat_index FROM series s "
        "JOIN raw_pulls r USING (pull_id) WHERE s.kind IN ('primary', 'repeat_test', 'repeat')"
    ).df()
    rows = []
    for (c, t), g in df.groupby(["country", "topic"]):
        if g.repeat_index.nunique() < 2:
            continue
        w = g.pivot_table(index="week", columns="repeat_index", values="value")
        base = w[0]
        for r in w.columns.drop(0):
            d = (w[r] - base).abs()
            rows.append([c, t, r, int((d > 0).sum()), float(d.max()), float(d.mean())])
    return pd.DataFrame(
        rows,
        columns=[
            "country",
            "topic",
            "repeat_index",
            "weeks_differing",
            "max_abs_diff",
            "mean_abs_diff",
        ],
    )


def series_noise(con: duckdb.DuckDBPyConnection, cfg: ProjectConfig) -> pd.DataFrame:
    """Distribution of the per-series mean weekly CV by topic family."""
    df = con.execute(
        "SELECT country, topic, avg(cv) AS mean_cv FROM series_agg WHERE n_pulls > 1 GROUP BY ALL"
    ).df()
    df["family"] = df.topic.map({t.id: t.family for t in cfg.topics.enabled()})
    limit = cfg.settings.quality.max_mean_cv
    return df.groupby("family").mean_cv.agg(
        series="count",
        median="median",
        p90=lambda s: s.quantile(0.9),
        above_limit=lambda s: int((s > limit).sum()),
    )


def anchor_check(con: duckdb.DuckDBPyConnection, cfg: ProjectConfig) -> pd.DataFrame:
    """Seasonal strength of the anchor vs the placebo distribution per country."""
    agg = con.execute("SELECT country, topic, week, mean FROM series_agg ORDER BY week").df()
    anchor = cfg.settings.anchor_topic
    placebos = {t.id for t in cfg.topics.enabled("placebo")}
    rows = []
    for c, g in agg.groupby("country"):
        fs = {
            t: seasonal_strength(s["mean"])
            for t, s in g.groupby("topic")
            if t in placebos | {anchor}
        }
        if anchor not in fs:
            continue
        p = np.array([v for t, v in fs.items() if t != anchor])
        rows.append([c, fs[anchor], np.median(p) if len(p) else np.nan,
                     float((p <= fs[anchor]).mean()) if len(p) else np.nan])  # fmt: skip
    return pd.DataFrame(
        rows, columns=["country", "anchor_Fs", "placebo_median_Fs", "anchor_percentile"]
    )


def request_counts(con: duckdb.DuckDBPyConnection, error_log: Path) -> pd.DataFrame:
    done = con.execute(
        "SELECT p.purpose, count(*) FROM pull_plan p "
        "JOIN raw_pulls r USING (request_hash) GROUP BY 1"
    ).fetchall()
    planned = con.execute("SELECT purpose, count(*) FROM pull_plan GROUP BY 1").fetchall()
    errors = Counter()
    if error_log.exists():
        for line in error_log.read_text(encoding="utf-8").splitlines():
            errors[json.loads(line)["purpose"]] += 1
    df = pd.DataFrame(planned, columns=["purpose", "planned"]).merge(
        pd.DataFrame(done, columns=["purpose", "successful"]), how="left"
    )
    df["successful"] = df["successful"].fillna(0).astype(int)
    df["failed_attempts"] = df.purpose.map(errors).fillna(0).astype(int)
    return df.sort_values("purpose").reset_index(drop=True)  # GROUP BY order is not stable


def coverage_markdown(status: pd.DataFrame, cfg: ProjectConfig) -> str:
    iso2s = list(cfg.countries.by_iso2())
    lines = ["| topic | family | " + " | ".join(iso2s) + " |", "|---|---|" + "---|" * len(iso2s)]
    for t in cfg.topics.enabled():
        s = status[status.topic == t.id].set_index("country")["status"]
        lines.append(f"| {t.id} | {t.family} | " + " | ".join(SYMBOL[s[c]] for c in iso2s) + " |")
    return "\n".join(lines)


def build_tables(con: duckdb.DuckDBPyConnection, cfg: ProjectConfig, interim: Path) -> str:
    flags = con.execute("SELECT country, topic, flag, value, threshold, details FROM flags").df()
    status = series_status(cfg, flags)
    agg = con.execute("SELECT cv, n_pulls FROM series_agg").df()
    rt = repeat_test(con)
    anchor = anchor_check(con, cfg)
    req = request_counts(con, interim / "pull_errors.jsonl")
    out = ["# Phase 1 tables (generated by `cuffing report-phase1`; do not edit)", ""]

    counts = Counter(status.status)
    usable = (counts["green"] + counts["amber"]) / len(status)
    rel = status[status.family.isin(["formation", "dissolution"])]
    rel_usable = rel.status.isin(["green", "amber"]).mean()
    out += [
        "## Gate 1a",
        "",
        f"- Series: {len(status)} (= {len(cfg.countries.countries)} countries × "
        f"{len(cfg.topics.enabled())} topics)",
        f"- Green {counts['green']}, amber {counts['amber']}, red {counts['red']}",
        f"- **Usable (green + amber): {usable:.1%}** (threshold 80%)",
        f"- Relationship families only (formation + dissolution): {rel_usable:.1%} of {len(rel)}",
        "",
        "## Coverage matrix",
        "",
        "🟢 usable · 🟡 usable with caveat · 🔴 unusable",
        "",
        coverage_markdown(status, cfg),
        "",
        "## Flags (counts)",
        "",
        md_table(flags.groupby("flag").size().rename("series").to_frame(), index=True),
        "",
        "## Red series",
        "",
        md_table(status[status.status == "red"][["country", "topic", "reasons"]])
        if (status.status == "red").any()
        else "None.",
        "",
        "## Sampling noise",
        "",
    ]
    if (agg.n_pulls > 1).any():
        q = agg[agg.n_pulls > 1].cv.describe(percentiles=[0.5, 0.9, 0.99])
        out += [md_table(q.to_frame("CV across repeats (weekly)"), index=True), ""]
        out += ["### Mean CV per series, by family", ""]
        out += [md_table(series_noise(con, cfg), index=True), ""]
    else:
        out += ["All series have a single pull (n_pulls = 1); CV not measurable.", ""]
    test = cfg.settings.repeat_test
    rt = rt[
        rt.country.isin(test.countries)
        & rt.topic.isin(test.topics)
        & rt.repeat_index.isin(test.day_offsets)
    ]
    out += ["### Pre-registered repeat test (day 0 vs day +1 and +2)", ""]
    out += [md_table(rt) if len(rt) else "No repeat pulls yet.", ""]
    diag = diagnose_keyword_entity(con, cfg)
    out += ["## Keyword vs entity (diagnostic)", ""]
    if len(diag):
        out += [md_table(pd.crosstab(diag.topic, diag.diagnosis), index=True), ""]
        out += [md_table(diag.groupby("diagnosis")[["r", "r_weekly", "rel_entity",
                                                     "rel_keyword"]].median().round(2),
                         index=True), ""]  # fmt: skip
        gen = diag[diag.diagnosis == "genuine_disagreement"]
        out += ["### Genuine disagreements (native-speaker review)", ""]
        out += [md_table(gen.drop(columns="family").round(2)) if len(gen) else "None.", ""]
    out += ["## Anchor check (seasonal strength F_s of google_translate vs placebos)", ""]
    out += [md_table(anchor.round(3)) if len(anchor) else "Not available.", ""]
    out += ["## API requests", "", md_table(req), ""]
    status.to_csv(interim / "series_status.csv", index=False)
    return "\n".join(out)
