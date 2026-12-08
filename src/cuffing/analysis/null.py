"""Placebo null, empirical p-values and Benjamini-Hochberg (pre-registration B3).

Per-country empirical p-values cannot go below 1/(n_placebo + 1), so F_s is standardized
within each country and compared with the pooled placebo z-scores of all countries.
"""

from __future__ import annotations

import numpy as np
import pandas as pd
from statsmodels.stats.multitest import multipletests


def placebo_z(fs: pd.DataFrame, placebos: set[str]) -> tuple[pd.Series, np.ndarray]:
    """z of every series against its country's placebos, and the pooled placebo null.

    fs: columns country, topic, fs (usable series only). Non-placebo series are standardized
    with all placebos of their country; each placebo leave-one-out with the others.
    Returns (z indexed like fs, pooled null array).
    """
    z = pd.Series(np.nan, index=fs.index)
    null: list[float] = []
    for _, g in fs.groupby("country"):
        is_p = g.topic.isin(placebos)
        p_vals = g.loc[is_p, "fs"]
        if len(p_vals) < 3:
            continue
        mu, sd = p_vals.mean(), p_vals.std(ddof=1)
        z.loc[g.index[~is_p]] = (g.loc[~is_p, "fs"] - mu) / sd
        for idx, v in p_vals.items():
            rest = p_vals.drop(idx)
            zp = (v - rest.mean()) / rest.std(ddof=1)
            z.loc[idx] = zp
            null.append(zp)
    return z, np.asarray(null)


def empirical_p(z: pd.Series, null: np.ndarray) -> pd.Series:
    """One-sided p = (1 + #{null >= z}) / (1 + len(null))."""
    srt = np.sort(null)
    ge = len(srt) - np.searchsorted(srt, z.to_numpy(), side="left")
    p = (1 + ge) / (1 + len(srt))
    return pd.Series(np.where(z.isna(), np.nan, p), index=z.index)


def bh(p: pd.Series) -> pd.Series:
    """Benjamini-Hochberg q-values (NaN kept)."""
    q = pd.Series(np.nan, index=p.index)
    ok = p.notna()
    if ok.any():
        q[ok] = multipletests(p[ok], method="fdr_bh")[1]
    return q


def placebo_p95(fs: pd.DataFrame, placebos: set[str]) -> pd.Series:
    """95th percentile (type 7) of placebo F_s per country."""
    p = fs[fs.topic.isin(placebos)]
    return p.groupby("country")["fs"].quantile(0.95)
