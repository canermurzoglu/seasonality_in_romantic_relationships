"""Phase 2 tables and figures (written to results/phase_2_tables.md and results/figures/)."""

from __future__ import annotations

from pathlib import Path

import duckdb
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
from scipy.stats import norm  # noqa: E402

from cuffing.analysis import null, phase2  # noqa: E402
from cuffing.analysis.circular import week_to_angle  # noqa: E402
from cuffing.config.models import ProjectConfig  # noqa: E402
from cuffing.reporting.phase1 import md_table  # noqa: E402

MONTH_WEEKS = {"Jan": 1, "Feb": 5, "Mar": 9, "Apr": 14, "May": 18, "Jun": 23, "Jul": 27,
               "Aug": 31, "Sep": 36, "Oct": 40, "Nov": 44, "Dec": 49}  # fmt: skip
GROUP_COLOR = {"N": "#1f77b4", "S": "#d62728", "tropical": "#2ca02c"}
FAMILY_TITLE = {
    "formation": "Formation",
    "dissolution": "Dissolution",
    "control_climate": "Climate controls",
    "control_calendar": "Calendar controls",
}


def group_of(country: str) -> str:
    if country in phase2.NORTH:
        return "N"
    return "S" if country in phase2.SOUTH else "tropical"


def gate_markdown(label: str, g: dict) -> list[str]:
    lines = [f"**{label}: {g['decision']}**", "", "| family | countries passed | share | pass |",
             "|---|---|---|---|"]  # fmt: skip
    for fam, v in g["families"].items():
        passed = ", ".join(v["passed"]) or "–"
        verdict = "yes" if v["pass"] else "no"
        lines.append(
            f"| {fam} | {len(v['passed'])} of {v['countries']} ({passed}) | {v['share']:.0%} "
            f"| {verdict} |"
        )
    return [*lines, ""]


def posthoc_parametric(df: pd.DataFrame, cfg: ProjectConfig) -> pd.DataFrame:
    """POST HOC (not pre-registered): normal approximation of the pooled placebo z null.

    Removes the granularity limit of the empirical p (min 1/252). Same BH families and noise
    guard as the primary test.
    """
    placebos = {t.id for t in cfg.topics.enabled("placebo")}
    z, nl = null.placebo_z(df[["country", "topic"]].assign(fs=df.log_amplitude), placebos)
    p = pd.Series(norm.sf((z - nl.mean()) / nl.std(ddof=1)), index=df.index)
    p[df.topic.isin(placebos)] = np.nan
    out = df.copy()
    out["p_param"] = p
    out["q_param"] = phase2._bh_by_family(out, p)
    out["sig"] = (out.q_param <= phase2.ALPHA) & (out.q_noise <= phase2.ALPHA)
    return out


def polar_figure(df: pd.DataFrame, path: Path) -> None:
    fig, axes = plt.subplots(2, 2, subplot_kw={"projection": "polar"}, figsize=(10, 10))
    rmax = float(df[df.family.isin(FAMILY_TITLE)].peak_trough_ratio.max()) * 1.1
    for ax, fam in zip(axes.flat, FAMILY_TITLE, strict=True):
        f = df[df.family == fam]
        for grp, color in GROUP_COLOR.items():
            g = f[f.country.map(group_of) == grp]
            theta = week_to_angle(g.peak_week)
            r = g.peak_trough_ratio
            ax.scatter(theta[~g.sig], r[~g.sig], s=22, facecolors="none", edgecolors=color,
                       linewidths=0.9, label=f"{grp}")  # fmt: skip
            ax.scatter(theta[g.sig], r[g.sig], s=26, color=color)
        ax.set_theta_zero_location("N")
        ax.set_theta_direction(-1)
        ax.set_xticks(week_to_angle(list(MONTH_WEEKS.values())))
        ax.set_xticklabels(list(MONTH_WEEKS))
        ax.set_rscale("log")
        ax.set_rlim(1, rmax)  # same radial scale in all panels
        ax.set_title(f"{FAMILY_TITLE[fam]} (n = {len(f)})", pad=14)
    axes.flat[0].legend(loc="lower left", bbox_to_anchor=(-0.15, -0.12), fontsize=8)
    fig.suptitle(
        "Peak week of the seasonal profile (angle) and peak-to-trough ratio (radius, log)\n"
        "filled = significant (amplitude test + noise guard), open = not significant",
        fontsize=10,
    )
    fig.tight_layout()
    fig.savefig(path, dpi=130)
    plt.close(fig)


def amplitude_figure(df: pd.DataFrame, path: Path) -> None:
    countries = sorted(df.country.unique())
    fig, ax = plt.subplots(figsize=(11, 5))
    styles = {
        "placebo": ("#9e9e9e", "placebo"),
        "control_climate": ("#ff7f0e", "climate control"),
        "control_calendar": ("#9467bd", "calendar control"),
        "formation": ("#1f77b4", "formation"),
        "dissolution": ("#d62728", "dissolution"),
    }
    offsets = {"placebo": -0.3, "control_climate": -0.15, "control_calendar": 0.0,
               "formation": 0.15, "dissolution": 0.3}  # fmt: skip
    for fam, (color, label) in styles.items():
        f = df[df.family == fam]
        x = f.country.map({c: i for i, c in enumerate(countries)}) + offsets[fam]
        ax.scatter(x, f.peak_trough_ratio, s=10, color=color, alpha=0.75, label=label)
    ax.set_yscale("log")
    ax.set_xticks(range(len(countries)))
    ax.set_xticklabels(countries)
    ax.set_ylabel("peak-to-trough ratio of the seasonal profile (log)")
    ax.legend(ncol=5, fontsize=8, loc="upper center")
    ax.set_title("Seasonal amplitude by country and family (usable series)")
    fig.tight_layout()
    fig.savefig(path, dpi=130)
    plt.close(fig)


def build_tables(con: duckdb.DuckDBPyConnection, cfg: ProjectConfig, fig_dir: Path) -> str:
    df = con.execute("SELECT * FROM seasonality").df()
    profiles = con.execute("SELECT * FROM seasonal_profile").df()
    fig_dir.mkdir(parents=True, exist_ok=True)
    rel = df[df.family.isin(phase2.RELATIONSHIP)]
    checks = phase2.control_checks(df)
    out = ["# Phase 2 tables (generated by `cuffing report-phase2`; do not edit)", ""]

    out += ["## Positive-control checks (B4, evaluated before the gate)", ""]
    for k in ("C1", "C2"):
        c = checks[k]
        out.append(f"- {k} {c['family']}: {c['share_sig']:.0%} of {c['n']} series significant "
                   f"(> 50% required) → {'pass' if c['pass'] else 'FAIL'}")  # fmt: skip
    for k in ("C3", "C4"):
        c = checks[k]
        out.append(f"- {k} {c['family']}: {c['share_ok']:.0%} of evaluable topics ok "
                   f"(≥ 67% required) → {'pass' if c['pass'] else 'FAIL'}")  # fmt: skip
    out.append("")
    for k in ("C3", "C4"):
        t = checks[k]["table"]
        out += [md_table(t[t.evaluable].drop(columns="evaluable").round(1)), ""]
    sig_by_topic = (
        df[df.family.isin(phase2.CONTROLS)].groupby("topic")
        .agg(series=("sig", "size"), significant=("sig", "sum"))
    )  # fmt: skip
    out += [md_table(sig_by_topic, index=True), ""]

    out += ["## Gate 1", ""]
    out += gate_markdown("Primary (amendment 1: amplitude + noise guard)", phase2.gate(df))
    out += gate_markdown("S1: null without dictionary and calculator", phase2.gate(df, "sig_s1"))
    out += gate_markdown("S2: without TR and JP", phase2.gate_s2(df, cfg))
    out += gate_markdown("Secondary: original F_s test (B3)", phase2.gate(df, "sig_fs"))
    ph = posthoc_parametric(df, cfg)
    out += gate_markdown("POST HOC (not pre-registered): parametric p-values", phase2.gate(ph))
    ph_rel = ph[ph.family.isin(phase2.RELATIONSHIP)]
    out += [
        f"Post hoc: {int(ph_rel.sig.sum())} of {len(ph_rel)} relationship series significant "
        "with a normal approximation of the pooled placebo null (removes the 1/252 floor of the "
        "empirical p-value).",
        "",
    ]
    if ph_rel.sig.any():
        cols = ["country", "topic", "peak_trough_ratio", "z", "p_param", "q_param", "q_noise",
                "peak_week"]  # fmt: skip
        out += [md_table(ph_rel[ph_rel.sig][cols].round(4)), ""]

    out += ["## Summary by family", ""]
    summ = df.groupby("family").agg(
        series=("fs", "size"),
        ratio_median=("peak_trough_ratio", "median"),
        fs_median=("fs", "median"),
        z_median=("z", "median"),
        p_le_05=("p", lambda s: int((s <= 0.05).sum())),
        above_placebo_p95=("amp_above_p95", "sum"),
        noise_guard_q_le_05=("q_noise", lambda s: int((s <= 0.05).sum())),
        significant=("sig", "sum"),
    )
    out += [md_table(summ.round(3), index=True), ""]
    by_topic = rel.groupby(["family", "topic"]).agg(
        series=("fs", "size"),
        ratio_median=("peak_trough_ratio", "median"),
        z_median=("z", "median"),
        p_le_05=("p", lambda s: int((s <= 0.05).sum())),
        noise_ok=("q_noise", lambda s: int((s <= 0.05).sum())),
    )
    out += [md_table(by_topic.round(3), index=True), ""]

    out += ["## Relationship series (all usable)", ""]
    cols = ["country", "topic", "family", "peak_trough_ratio", "fs", "fs_lo", "fs_hi", "z", "p",
            "q", "p_noise", "q_noise", "sig", "peak_week", "trough_week", "ls_label"]  # fmt: skip
    out += [md_table(rel.sort_values(["family", "topic", "country"])[cols].round(3)), ""]

    out += ["## Circular statistics of peak weeks (B5)", ""]
    circ = phase2.circular_table(df)
    out += [md_table(circ[circ.n > 0].round(3)), ""]

    out += ["## Formation vs dissolution cross-correlation (B6)", ""]
    out += ["Positive lag = dissolution composite peaks after formation.", ""]
    out += [md_table(phase2.xcorr_table(df, profiles).round(3)), ""]

    anchor = df[df.topic == cfg.settings.anchor_topic][["country", "peak_trough_ratio", "fs",
                                                         "z", "p_noise"]]  # fmt: skip
    out += ["## Anchor (descriptive)", "", md_table(anchor.round(3)), ""]

    polar_figure(df, fig_dir / "phase2_polar.png")
    amplitude_figure(df, fig_dir / "phase2_amplitude.png")
    out += ["## Figures", "", "![polar](figures/phase2_polar.png)", "",
            "![amplitude](figures/phase2_amplitude.png)", ""]  # fmt: skip
    return "\n".join(out)
