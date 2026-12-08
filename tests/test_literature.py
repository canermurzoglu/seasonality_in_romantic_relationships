from __future__ import annotations

import datetime as dt

import numpy as np
import pytest

from cuffing.analysis import literature


def test_harmonic_fit_recovers_a_six_month_cycle():
    t = np.arange(58)
    monthly = 100 * (1 + 0.05 * np.cos(2 * np.pi * t / 6))
    r2, p, amp, peak = literature.harmonic_fit(monthly, 6)
    assert r2 > 0.99 and p < 1e-10
    assert amp == pytest.approx(5.0, abs=0.1)  # % of the mean
    assert min(peak, 6 - peak) < 0.05  # peak at the first month


def test_six_month_fit_ignores_a_yearly_cycle():
    t = np.arange(60)
    monthly = 100 * (1 + 0.05 * np.cos(2 * np.pi * t / 12))
    r2_6, _, amp_6, _ = literature.harmonic_fit(monthly, 6)
    r2_12, _, _, _ = literature.harmonic_fit(monthly, 12)
    assert r2_6 < 0.05 and amp_6 < 0.5 and r2_12 > 0.9


def test_ramadan_eid_dates_and_week_start():
    dates = literature.ramadan_eid_dates()
    assert (dt.date(2024, 3, 11), dt.date(2024, 4, 10)) in dates
    assert len(dates) == 5
    assert literature.sunday(dt.date(2024, 4, 10)) == dt.date(2024, 4, 7)
