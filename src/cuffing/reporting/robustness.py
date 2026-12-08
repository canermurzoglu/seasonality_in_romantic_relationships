"""Figure of the robustness checks A (sensitivity) and B2 (noise-corrected swing) -> results/."""

from __future__ import annotations

from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
from matplotlib.patches import Patch  # noqa: E402

from cuffing.analysis import phase2  # noqa: E402
from cuffing.reporting.paper_figures import COLORS, LABELS  # noqa: E402

FAMILIES = ["control_climate", "control_calendar", "placebo", "formation", "dissolution"]


def figure(inj: pd.DataFrame, debiased: pd.DataFrame, path: Path) -> None:
    """inj: output of robustness.injection; debiased: family medians of amp_noise, amp_debiased."""
    fig, (a, b) = plt.subplots(1, 2, figsize=(10, 4), gridspec_kw={"width_ratios": [1.1, 1]})

    x = inj.peak_to_trough.to_numpy()
    for fam in ("formation", "dissolution"):
        c = COLORS[fam]
        a.plot(x, 100 * inj[f"{fam}_sig_share"], "o-", color=c, label=f"{LABELS[fam]}: series")
        a.plot(x, 100 * inj[f"{fam}_countries"], "s--", color=c, mfc="white",
               label=f"{LABELS[fam]}: countries passing")  # fmt: skip
    a.axhline(100 * phase2.GATE_SHARE, color="black", lw=0.8, ls=":")
    a.text(x[0], 100 * phase2.GATE_SHARE + 2, "Gate 1 threshold (60% of countries)", fontsize=7)
    a.set_xscale("log")
    a.set_xticks(x, [f"{v:.2f}×\n(±{100 * r:.0f}%)" for v, r in zip(x, inj.a, strict=True)])
    a.minorticks_off()
    a.set_xlabel("Cycle added to every relationship series (peak-to-trough)")
    a.set_ylabel("Detected (%)")
    a.set_ylim(-3, 103)
    a.set_title("A. Smallest cycle the method detects", fontsize=9)
    a.legend(fontsize=7, loc="upper left")

    d = debiased.reindex(FAMILIES)
    pos = np.arange(len(d))
    b.bar(pos, d.amp_noise, color="#DDDDDD")
    b.bar(pos, d.amp_debiased, bottom=d.amp_noise, color=[COLORS[f] for f in FAMILIES])
    for i, v in enumerate(d.amp_debiased):
        b.text(i, d.amp_noise.iloc[i] + v + 0.03, f"{v:.2f}", ha="center", fontsize=7)
    names = {"control_climate": "Climate\ncontrols", "control_calendar": "Calendar\ncontrols",
             "placebo": "Placebos\n(everyday)", "formation": "Formation",
             "dissolution": "Dissolution"}  # fmt: skip
    b.set_xticks(pos, [names[f] for f in FAMILIES], fontsize=7)
    b.set_ylabel("Yearly swing, median (log scale units)")
    b.set_title("B2. Yearly swing beyond noise", fontsize=9)
    b.legend(handles=[Patch(color="#DDDDDD", label="expected from noise alone"),
                      Patch(color="#555555", label="beyond noise (family colour)")],
             fontsize=7, loc="upper right")  # fmt: skip
    for ax in (a, b):
        ax.spines[["top", "right"]].set_visible(False)
    fig.tight_layout()
    fig.savefig(path, dpi=200)
    plt.close(fig)
