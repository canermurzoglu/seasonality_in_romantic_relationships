"""Circular statistics on peak weeks (pre-registration B5) and profile cross-correlation (B6)."""

from __future__ import annotations

import numpy as np
import pandas as pd

WEEKS = 52


def week_to_angle(week) -> np.ndarray:
    return 2 * np.pi * (np.asarray(week, dtype=float) - 1) / WEEKS


def angle_to_week(angle: float) -> float:
    return float((angle % (2 * np.pi)) * WEEKS / (2 * np.pi) + 1)


def circular_summary(weeks) -> dict:
    """Circular mean (ISO week), mean resultant length R, Rayleigh Z and p."""
    theta = week_to_angle(weeks)
    n = len(theta)
    if n == 0:
        return {
            "n": 0,
            "mean_week": np.nan,
            "R": np.nan,
            "rayleigh_z": np.nan,
            "rayleigh_p": np.nan,
        }
    c, s = np.cos(theta).sum(), np.sin(theta).sum()
    rn = float(np.hypot(c, s))
    r = rn / n
    z = n * r**2
    # Zar (2010), eq. 27.4: finite-sample approximation
    p = float(np.exp(np.sqrt(1 + 4 * n + 4 * (n**2 - rn**2)) - (1 + 2 * n)))
    return {
        "n": n,
        "mean_week": angle_to_week(np.arctan2(s, c)) if rn > 0 else np.nan,
        "R": r,
        "rayleigh_z": z,
        "rayleigh_p": min(max(p, 0.0), 1.0),
    }


def week_distance(a: float, b: float) -> float:
    """Circular distance between two week positions, 0..26."""
    d = abs(a - b) % WEEKS
    return float(min(d, WEEKS - d))


def zscore(profile: pd.Series) -> pd.Series:
    sd = profile.std(ddof=0)
    return (profile - profile.mean()) / sd if sd > 0 else profile * 0


def circular_xcorr(a: np.ndarray, b: np.ndarray, max_lag: int = 26) -> pd.Series:
    """corr(a(t), b(t + lag)) for lag in -max_lag..max_lag on circular 52-week profiles.

    A positive lag at the maximum means b peaks after a.
    """
    out = {}
    for lag in range(-max_lag, max_lag + 1):
        out[lag] = float(np.corrcoef(a, np.roll(b, -lag))[0, 1])
    return pd.Series(out)
