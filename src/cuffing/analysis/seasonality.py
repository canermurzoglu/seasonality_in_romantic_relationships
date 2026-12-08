"""Per-series seasonality metrics (Phase 2, pre-registration B2 in docs/preregistration.md).

STL(period 52, seasonal 7, robust) on log(1 + value); seasonal strength F_s; 52-week seasonal
profile by ISO week; peak/trough week; amplitude; Lomb-Scargle dominant period; moving-block
bootstrap of the remainder for a confidence interval on F_s.
"""

from __future__ import annotations

import datetime as dt
from dataclasses import dataclass

import numpy as np
import pandas as pd
from scipy.signal import lombscargle
from statsmodels.tsa.seasonal import STL

PERIOD = 52
STL_SEASONAL = 7
LS_N_FREQ = 2000
LS_MIN_FREQ = 1 / 260
LS_MAX_FREQ = 1 / 4
BOOT_BLOCK = 13
BOOT_B = 999
BOOT_SEED = 20261022


@dataclass(frozen=True)
class StlFit:
    trend: np.ndarray
    seasonal: np.ndarray
    resid: np.ndarray


def stl_fit(y: np.ndarray) -> StlFit:
    res = STL(y, period=PERIOD, seasonal=STL_SEASONAL, robust=True).fit()
    return StlFit(np.asarray(res.trend), np.asarray(res.seasonal), np.asarray(res.resid))


def seasonal_strength(seasonal: np.ndarray, resid: np.ndarray) -> float:
    """F_s = max(0, 1 - Var(R) / Var(S + R))."""
    denom = np.var(seasonal + resid)
    return float(max(0.0, 1 - np.var(resid) / denom)) if denom > 0 else 0.0


def iso_weeks(weeks: list[dt.date] | pd.Series) -> np.ndarray:
    """ISO week (1..52) of each Sunday-start week, taken from its Monday (6 of the 7 days)."""
    monday = pd.to_datetime(pd.Series(weeks)) + pd.Timedelta(days=1)
    return monday.dt.isocalendar().week.clip(upper=52).to_numpy(dtype=int)


def seasonal_profile(seasonal: np.ndarray, woy: np.ndarray) -> pd.Series:
    """Mean seasonal component per ISO week 1..52."""
    return pd.Series(seasonal).groupby(woy).mean().reindex(range(1, PERIOD + 1))


def dominant_period(y_detrended: np.ndarray) -> float:
    """Period (weeks) with maximal Lomb-Scargle power."""
    t = np.arange(len(y_detrended), dtype=float)
    freqs = np.linspace(LS_MIN_FREQ, LS_MAX_FREQ, LS_N_FREQ)
    y = y_detrended - y_detrended.mean()
    if np.allclose(y, 0):
        return float("nan")
    power = lombscargle(t, y, 2 * np.pi * freqs)
    return float(1 / freqs[int(np.argmax(power))])


def period_label(period: float) -> str:
    if 48 <= period <= 56:
        return "annual"
    if 24 <= period <= 28:
        return "semi-annual"
    return "other"


def block_bootstrap_fs(
    fit: StlFit, b: int = BOOT_B, block: int = BOOT_BLOCK, seed: int = BOOT_SEED
) -> np.ndarray:
    """F_s of b series rebuilt as trend + seasonal + moving-block-resampled remainder."""
    rng = np.random.default_rng(seed)
    n = len(fit.resid)
    n_blocks = -(-n // block)
    out = np.empty(b)
    for i in range(b):
        starts = rng.integers(0, n - block + 1, size=n_blocks)
        resid = np.concatenate([fit.resid[s : s + block] for s in starts])[:n]
        f = stl_fit(fit.trend + fit.seasonal + resid)
        out[i] = seasonal_strength(f.seasonal, f.resid)
    return out


def series_metrics(values: np.ndarray, weeks: list[dt.date]) -> tuple[dict, StlFit, pd.Series]:
    """All B2 metrics except the bootstrap. Returns (metrics, STL fit, 52-week profile)."""
    y = np.log1p(np.asarray(values, dtype=float))
    fit = stl_fit(y)
    prof = seasonal_profile(fit.seasonal, iso_weeks(weeks))
    period = dominant_period(y - fit.trend)
    amplitude = float(prof.max() - prof.min())
    metrics = {
        "fs": seasonal_strength(fit.seasonal, fit.resid),
        "peak_week": int(prof.idxmax()),
        "trough_week": int(prof.idxmin()),
        "amplitude": amplitude,
        "peak_trough_ratio": float(np.exp(amplitude)),
        "ls_period": period,
        "ls_label": period_label(period),
    }
    return metrics, fit, prof


def bootstrap_ci(args: tuple[np.ndarray, int, int]) -> tuple[float, float]:
    """95% percentile CI of F_s for one series (top-level so it can run in a process pool)."""
    values, b, seed = args
    fit = stl_fit(np.log1p(np.asarray(values, dtype=float)))
    fs = block_bootstrap_fs(fit, b=b, seed=seed)
    lo, hi = np.percentile(fs, [2.5, 97.5])
    return float(lo), float(hi)


NOISE_PERM = 999


def noise_test(y: np.ndarray, trend: np.ndarray, n_perm: int = NOISE_PERM, seed: int = 0) -> float:
    """Year-shift noise guard (amendment 1): does the seasonal pattern line up across years?

    (y - trend) is split into consecutive 52-week years; the statistic is the range of the mean
    profile over years. Null: each year circularly shifted by an independent random offset.
    Returns p = (1 + #{null >= observed}) / (n_perm + 1).
    """
    d = np.asarray(y - trend, dtype=float)
    n_years = len(d) // PERIOD
    yd = d[: n_years * PERIOD].reshape(n_years, PERIOD)
    obs = np.ptp(yd.mean(axis=0))
    rng = np.random.default_rng(seed)
    shifts = rng.integers(0, PERIOD, size=(n_perm, n_years))
    idx = (np.arange(PERIOD)[None, None, :] + shifts[:, :, None]) % PERIOD
    perm = np.take_along_axis(np.broadcast_to(yd, (n_perm, n_years, PERIOD)), idx, axis=2)
    null = np.ptp(perm.mean(axis=1), axis=1)
    return float((1 + (null >= obs).sum()) / (n_perm + 1))
