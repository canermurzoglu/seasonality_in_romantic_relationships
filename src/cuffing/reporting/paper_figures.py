"""Publication figures 1-8 of the null-result write-up (PNG 300 dpi + vector PDF).

Colours: Okabe-Ito (colour-blind safe). All values come from the Phase 2 tables in DuckDB.
"""

from __future__ import annotations

from pathlib import Path

import duckdb
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

from cuffing.analysis import circular, null, phase2  # noqa: E402
from cuffing.config.models import ProjectConfig  # noqa: E402

COLORS = {
    "control_climate": "#E69F00",
    "control_calendar": "#CC79A7",
    "formation": "#0072B2",
    "dissolution": "#D55E00",
    "placebo": "#999999",
}
LABELS = {
    "control_climate": "Climate controls",
    "control_calendar": "Calendar controls",
    "formation": "Formation",
    "dissolution": "Dissolution",
    "placebo": "Placebos (everyday searches)",
}
MONTH_TICKS = [1, 5, 9, 14, 18, 23, 27, 31, 36, 40, 44, 49]
MONTH_NAMES = ["J", "F", "M", "A", "M", "J", "J", "A", "S", "O", "N", "D"]
HEMI = {"North": phase2.NORTH, "South": phase2.SOUTH}

plt.rcParams.update({
    "font.size": 8, "axes.titlesize": 9, "axes.labelsize": 8, "legend.fontsize": 7,
    "axes.spines.top": False, "axes.spines.right": False, "figure.dpi": 100,
})  # fmt: skip


def _save(fig, out: Path, name: str) -> list[Path]:
    paths = [out / f"{name}.png", out / f"{name}.pdf"]
    fig.savefig(paths[0], dpi=300, bbox_inches="tight")
    fig.savefig(paths[1], bbox_inches="tight")
    plt.close(fig)
    return paths


def _month_axis(ax) -> None:
    ax.set_xticks(MONTH_TICKS)
    ax.set_xticklabels(MONTH_NAMES)
    ax.set_xlim(1, 52)


def _pct(log_values) -> np.ndarray:
    """Seasonal component on the log scale -> % deviation from the yearly level."""
    return 100 * (np.exp(np.asarray(log_values, dtype=float)) - 1)


def load(con: duckdb.DuckDBPyConnection) -> tuple[pd.DataFrame, pd.DataFrame]:
    seas = con.execute("SELECT * FROM seasonality").df()
    prof = con.execute("SELECT * FROM seasonal_profile").df()
    prof = prof.merge(seas[["country", "topic", "family"]], on=["country", "topic"])
    prof["pct"] = _pct(prof.value)
    return seas, prof


def fig_profiles(prof: pd.DataFrame, out: Path) -> list[Path]:
    """Fig 1: per-topic median profiles by hemisphere vs the placebo envelope."""
    fams = ["control_climate", "control_calendar", "formation", "dissolution"]
    fig, axes = plt.subplots(2, 4, figsize=(7.2, 3.6), sharex=True)
    for r, (hemi, members) in enumerate(HEMI.items()):
        h = prof[prof.country.isin(members)]
        pl = h[h.family == "placebo"].groupby("iso_week").pct
        lo, hi = pl.quantile(0.05), pl.quantile(0.95)
        for c, fam in enumerate(fams):
            ax = axes[r, c]
            ax.fill_between(lo.index, lo, hi, color=COLORS["placebo"], alpha=0.35, lw=0)
            f = h[h.family == fam]
            for _topic, g in f.groupby("topic"):
                med = g.groupby("iso_week").pct.median()
                ax.plot(med.index, med.to_numpy(), color=COLORS[fam], lw=0.9, alpha=0.85)
            ax.axhline(0, color="black", lw=0.4)
            ax.set_ylim(-60, {"control_climate": 250, "control_calendar": 400}.get(fam, 110))
            _month_axis(ax)
            if r == 0:
                ax.set_title(LABELS[fam])
            if c == 0:
                ax.set_ylabel(f"{hemi}\n% vs yearly level")
    handles = [plt.Rectangle((0, 0), 1, 1, color=COLORS["placebo"], alpha=0.35)]
    handles += [plt.Line2D([], [], color=COLORS[f]) for f in fams]
    labels = ["Placebos (everyday searches), 5–95% of series"] + [LABELS[f] for f in fams]
    fig.tight_layout(rect=(0, 0.07, 1, 1))
    fig.legend(handles, labels, loc="lower center", ncol=5, frameon=False,
               bbox_to_anchor=(0.5, 0.0))  # fmt: skip
    fig.text(0.5, -0.03, "Each line: one topic, median over the countries of the hemisphere. "
             "Control panels use wider y-axes.", ha="center", fontsize=7)  # fmt: skip
    return _save(fig, out, "fig1_seasonal_profiles")


def fig_amplitude(seas: pd.DataFrame, out: Path) -> list[Path]:
    """Fig 2: peak-to-trough ratio by family (all usable series)."""
    order = ["control_climate", "control_calendar", "formation", "dissolution", "placebo"]
    fig, ax = plt.subplots(figsize=(5.4, 3.2))
    rng = np.random.default_rng(1)
    pl = seas[seas.family == "placebo"].peak_trough_ratio
    ax.axhspan(pl.quantile(0.05), pl.quantile(0.95), color=COLORS["placebo"], alpha=0.2, lw=0)
    for i, fam in enumerate(order):
        v = seas[seas.family == fam].peak_trough_ratio.to_numpy()
        ax.scatter(i + rng.uniform(-0.25, 0.25, len(v)), v, s=5, color=COLORS[fam], alpha=0.6,
                   lw=0)  # fmt: skip
        ax.boxplot(v, positions=[i], widths=0.55, showfliers=False, patch_artist=True,
                   boxprops={"facecolor": "none", "linewidth": 0.8},
                   medianprops={"color": "black", "linewidth": 1.2},
                   whiskerprops={"linewidth": 0.8}, capprops={"linewidth": 0.8})  # fmt: skip
    ax.set_yscale("log")
    ax.set_yticks([1, 1.5, 2, 3, 5, 10, 30, 100])
    ax.set_yticklabels(["1", "1.5", "2", "3", "5", "10", "30", "100"])
    ax.set_ylim(0.97, 120)
    ax.set_xticks(range(len(order)))
    names = [LABELS[f].replace(" (everyday searches)", "").replace(" ", "\n") for f in order]
    counts = [int((seas.family == f).sum()) for f in order]
    ax.set_xticklabels([f"{n}\n(n = {c})" for n, c in zip(names, counts, strict=True)])
    ax.set_ylabel("Peak-to-trough ratio of the yearly profile")
    ax.set_title("Size of the seasonal swing (grey band: placebos, 5–95%)")
    fig.tight_layout()
    return _save(fig, out, "fig2_amplitude_by_family")


def fig_hemispheres(seas: pd.DataFrame, out: Path) -> list[Path]:
    """Fig 3: peak-week difference between hemispheres per topic (0 = same week, 26 = opposite).

    Marker size and opacity: consistency of the peak week across countries (smaller R of the two
    hemispheres); a difference is only meaningful when the peaks are consistent.
    """
    fams = ["control_climate", "control_calendar", "formation", "dissolution"]
    rows = []
    for (fam, topic), g in seas[seas.family.isin(fams)].groupby(["family", "topic"]):
        n, s_ = g[g.country.isin(phase2.NORTH)], g[g.country.isin(phase2.SOUTH)]
        if len(n) < 3 or len(s_) < 3:
            continue
        cn, cs = circular.circular_summary(n.peak_week), circular.circular_summary(s_.peak_week)
        delta = circular.week_distance(cn["mean_week"], cs["mean_week"])
        rows.append({"family": fam, "topic": topic, "r": min(cn["R"], cs["R"]), "delta": delta})
    t = pd.DataFrame(rows)
    t["fam_order"] = t.family.map({f: i for i, f in enumerate(fams)})
    t = t.sort_values(["fam_order", "delta"], ascending=[False, True]).reset_index(drop=True)
    fig, ax = plt.subplots(figsize=(4.6, 5.0))
    ax.axvspan(0, 8, color="#CC79A7", alpha=0.10, lw=0)
    ax.axvspan(18, 26, color="#E69F00", alpha=0.12, lw=0)
    for i, r in t.iterrows():
        ax.scatter(r.delta, i, s=15 + 160 * r.r, color=COLORS[r.family],
                   alpha=0.35 + 0.65 * r.r, edgecolors="white", lw=0.5)  # fmt: skip
    ax.set_yticks(range(len(t)))
    ax.set_yticklabels([x.replace("_", " ") for x in t.topic])
    ax.set_xlim(-0.5, 26.5)
    ax.set_xticks([0, 4, 8, 13, 18, 22, 26])
    ax.set_xlabel("Weeks between the mean peak in the North and in the South")
    ax.text(4, len(t) - 0.2, "calendar:\nsame time", ha="center", fontsize=6.5, va="bottom")
    ax.text(22, len(t) - 0.2, "climate:\nhalf a year apart", ha="center", fontsize=6.5,
            va="bottom")  # fmt: skip
    ax.set_ylim(-0.7, len(t) + 1.3)
    ax.set_title("Hemisphere test, one row per topic")
    handles = [plt.Line2D([], [], marker="o", ls="", color=COLORS[f], label=LABELS[f])
               for f in fams]  # fmt: skip
    handles += [plt.Line2D([], [], marker="o", ls="", color="#555555", markersize=ms,
                           alpha=a, label=lab)
                for ms, a, lab in ((3, 0.4, "peak inconsistent (R ≈ 0.1)"),
                                   (8, 1.0, "peak consistent (R ≈ 0.9)"))]  # fmt: skip
    ax.legend(
        handles=handles,
        frameon=False,
        loc="upper center",
        fontsize=6.5,
        ncol=2,
        bbox_to_anchor=(0.4, -0.1),
    )
    fig.tight_layout()
    return _save(fig, out, "fig3_hemisphere_test")


def fig_topics(seas: pd.DataFrame, cfg: ProjectConfig, out: Path) -> list[Path]:
    """Fig 5: per-topic z vs placebos (median and range over countries) with the null."""
    placebos = {t.id for t in cfg.topics.enabled("placebo")}
    _, nl = null.placebo_z(seas[["country", "topic"]].assign(fs=seas.log_amplitude), placebos)
    fams = ["control_climate", "control_calendar", "formation", "dissolution"]
    d = seas[seas.family.isin(fams)]
    stats = d.groupby(["family", "topic"]).z.agg(["median", "min", "max", "size"]).reset_index()
    stats["fam_order"] = stats.family.map({f: i for i, f in enumerate(fams)})
    stats = stats.sort_values(["fam_order", "median"], ascending=[False, True]).reset_index(
        drop=True
    )
    fig, ax = plt.subplots(figsize=(4.6, 5.4))
    q95, qmax = np.quantile(nl, 0.95), nl.max()
    ax.axvspan(nl.min(), qmax, color=COLORS["placebo"], alpha=0.18, lw=0)
    ax.axvline(q95, color="black", lw=0.8, ls="--")
    for i, r in stats.iterrows():
        ax.plot([r["min"], r["max"]], [i, i], color=COLORS[r.family], lw=1.0, alpha=0.6)
        ax.scatter(r["median"], i, color=COLORS[r.family], s=22, zorder=3)
    ax.set_yticks(range(len(stats)))
    ax.set_yticklabels([f"{t.replace('_', ' ')} ({n})" for t, n in zip(stats.topic, stats["size"],
                                                                      strict=True)])  # fmt: skip
    ax.set_xlabel("Seasonal amplitude, z vs the country's placebos")
    ax.set_title("Topics vs the placebo null\n(dot: median over countries, line: range)")
    ax.text(q95 + 0.1, -0.9, "placebo 95th pct.", fontsize=6.5, va="center")
    ax.text(nl.min() + 0.1, -0.9, "range of placebo z", fontsize=6.5, color="#555555",
            va="center")  # fmt: skip
    handles = [plt.Line2D([], [], marker="o", ls="", color=COLORS[f], label=LABELS[f])
               for f in fams]  # fmt: skip
    ax.legend(
        handles=handles, frameon=False, loc="upper center", ncol=2, bbox_to_anchor=(0.4, -0.1)
    )
    ax.set_ylim(-1.5, len(stats) - 0.3)
    fig.tight_layout()
    return _save(fig, out, "fig5_topics_vs_null")


def fig_examples(con: duckdb.DuckDBPyConnection, out: Path) -> list[Path]:
    """Fig 4: raw weekly series (mean of 5 pulls, band = range) for DE and AU."""
    picks = [
        ("ice_cream", "control_climate"),
        ("christmas_tree", "control_calendar"),
        ("dating_app", "formation"),
        ("divorce", "dissolution"),
        ("pdf", "placebo"),
    ]
    df = con.execute(
        """SELECT s.country, s.topic, s.week, a.mean, min(s.value) AS lo, max(s.value) AS hi
           FROM series s JOIN series_agg a USING (country, topic, week)
           WHERE s.kind IN ('primary', 'repeat', 'repeat_test') AND s.country IN ('DE', 'AU')
             AND s.topic IN ('ice_cream', 'christmas_tree', 'dating_app', 'divorce', 'pdf')
           GROUP BY s.country, s.topic, s.week, a.mean ORDER BY s.week"""
    ).df()
    df["week"] = pd.to_datetime(df.week)
    fig, axes = plt.subplots(len(picks), 2, figsize=(7.2, 6.4), sharex=True)
    for r, (topic, fam) in enumerate(picks):
        for c, (country, name) in enumerate((("DE", "Germany (North)"),
                                              ("AU", "Australia (South)"))):  # fmt: skip
            ax = axes[r, c]
            g = df[(df.country == country) & (df.topic == topic)]
            ax.fill_between(g.week, g.lo, g.hi, color=COLORS[fam], alpha=0.25, lw=0)
            ax.plot(g.week, g["mean"], color=COLORS[fam], lw=0.8)
            ax.set_ylim(0, 105)
            for y in range(2022, 2027):
                ax.axvline(pd.Timestamp(f"{y}-01-01"), color="#cccccc", lw=0.5, zorder=0)
            if r == 0:
                ax.set_title(name)
            if c == 0:
                ax.set_ylabel(f"{topic.replace('_', ' ')}\n(0–100)")
    fig.text(0.5, -0.01, "Line: mean of 5 pulls; band: range across pulls; grey lines: 1 January.",
             ha="center", fontsize=7)  # fmt: skip
    fig.tight_layout()
    return _save(fig, out, "fig4_example_series")


def fig_holidays(prof: pd.DataFrame, out: Path) -> list[Path]:
    """Fig 6: profiles around the turn of the year (median over all series per family)."""
    weeks = list(range(44, 53)) + list(range(1, 10))
    fig, ax = plt.subplots(figsize=(4.6, 3.0))
    for fam in ("placebo", "formation", "dissolution"):
        f = prof[prof.family == fam].groupby("iso_week").pct
        med, lo, hi = f.median(), f.quantile(0.25), f.quantile(0.75)
        x = np.arange(len(weeks))
        ax.fill_between(x, lo.reindex(weeks), hi.reindex(weeks), color=COLORS[fam], alpha=0.15,
                        lw=0)  # fmt: skip
        ax.plot(x, med.reindex(weeks), color=COLORS[fam], lw=1.4, label=LABELS[fam])
    ax.axhline(0, color="black", lw=0.4)
    ax.axvline(weeks.index(52), color="#555555", lw=0.6, ls=":")
    ax.text(weeks.index(52) + 0.1, ax.get_ylim()[1] * 0.92, "Christmas week", fontsize=6.5)
    ax.set_xticks(range(0, len(weeks), 2))
    ax.set_xticklabels([str(w) for w in weeks[::2]])
    ax.set_xlabel("ISO week")
    ax.set_ylabel("% vs yearly level (median, IQR)")
    ax.set_title("Turn of the year: everyday searches dip,\nrelationship searches rise slightly")
    ax.legend(frameon=False, loc="lower left")
    fig.tight_layout()
    return _save(fig, out, "fig6_turn_of_year")


def build(con: duckdb.DuckDBPyConnection, cfg: ProjectConfig, out: Path) -> list[Path]:
    out.mkdir(parents=True, exist_ok=True)
    seas, prof = load(con)
    paths: list[Path] = []
    paths += fig_profiles(prof, out)
    paths += fig_amplitude(seas, out)
    paths += fig_hemispheres(seas, out)
    paths += fig_topics(seas, cfg, out)
    paths += fig_examples(con, out)
    paths += fig_holidays(prof, out)
    # Fig 7 (exploratory): placebo dips during local school holidays
    from cuffing.reporting.exploratory import figure, hemisphere_profiles

    hp = hemisphere_profiles(con)
    for ext in ("png", "pdf"):
        figure(hp, out / f"fig7_holiday_share.{ext}")
        paths.append(out / f"fig7_holiday_share.{ext}")
    paths += fig_events(con, out)
    return paths


def fig_events(con: duckdb.DuckDBPyConnection, out: Path) -> list[Path]:
    """Fig 8 (post hoc): event-week excess vs placebos per country, formation."""
    from cuffing.analysis.robustness import event_country_signs

    _, d = event_country_signs(con)
    events = [("new_year", "New Year week"), ("christmas", "Christmas week"),
              ("valentines_day", "Valentine's Day\n(Dia dos Namorados in BR)")]  # fmt: skip
    d = d[d.family == "formation"].copy()
    d.loc[d.event == "dia_dos_namorados", "event"] = "valentines_day"
    order = ["DE", "NL", "GB", "US", "PL", "BR", "AR", "AU", "ZA", "TR", "EG", "ID", "IN", "JP"]
    fig, axes = plt.subplots(1, 3, figsize=(7.2, 3.6), sharey=True)
    for ax, (ev, title) in zip(axes, events, strict=True):
        e = d[d.event == ev].set_index("country").reindex(order)
        y = np.arange(len(order))[::-1]
        colors = [COLORS["formation"] if v > 0 else "#999999" for v in e.diff_pct.fillna(0)]
        ax.barh(y, e.diff_pct.fillna(0), color=colors, height=0.65)
        ax.axvline(0, color="black", lw=0.6)
        ax.set_title(title)
        ax.set_xlabel("% vs everyday searches")
        for yy, v in zip(y, e.diff_pct, strict=True):
            if pd.isna(v):
                ax.text(0.5, yy, "n/a", va="center", fontsize=6, color="#777777")
    axes[0].set_yticks(np.arange(len(order))[::-1])
    axes[0].set_yticklabels(order)
    fig.text(0.5, -0.03, "Formation topics, raw weekly value in the event week relative to weeks "
             "±2 to ±5, minus the same for the country's placebos (mean over 2021–2026).",
             ha="center", fontsize=7)  # fmt: skip
    fig.tight_layout()
    return _save(fig, out, "fig8_event_weeks")
