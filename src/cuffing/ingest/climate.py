"""Weather covariates from the Open-Meteo archive API (ERA5-based; CC BY 4.0).

Per weather point: daily mean temperature and precipitation for the analysis window and for the
1991-2020 base period. The base period gives a smoothed day-of-year climatology (for weekly
anomalies) and monthly normals (for the Köppen-Geiger class). Country values are the
population-weighted average of the points. Responses are cached as
parquet so interrupted fetches resume.
"""

from __future__ import annotations

import datetime as dt
import time
from pathlib import Path

import numpy as np
import pandas as pd
import requests

ARCHIVE_URL = "https://archive-api.open-meteo.com/v1/archive"
DAILY_VARS = ("temperature_2m_mean", "precipitation_sum")
SMOOTH_DAYS = 31


class OpenMeteoLimit(RuntimeError):
    """Open-Meteo rate limit reached; rerun later (cached requests are not repeated)."""


def fetch_daily(
    lat: float, lon: float, start: dt.date, end: dt.date, cache: Path, session=None
) -> pd.DataFrame:
    """Daily temperature (°C) and precipitation (mm) for one point, cached on disk."""
    path = cache / f"{lat:.4f}_{lon:.4f}_{start}_{end}.parquet"
    if path.exists():
        return pd.read_parquet(path)
    session = session or requests
    params = {
        "latitude": lat,
        "longitude": lon,
        "start_date": start.isoformat(),
        "end_date": end.isoformat(),
        "daily": ",".join(DAILY_VARS),
        "timezone": "auto",
    }
    for attempt in range(5):
        r = session.get(ARCHIVE_URL, params=params, timeout=180)
        if r.status_code == 200:
            break
        if r.status_code == 429:
            reason = r.json().get("reason", "") if r.content else ""
            if "daily" in reason.lower() or "hourly" in reason.lower() or attempt == 4:
                raise OpenMeteoLimit(reason or "HTTP 429")
            time.sleep(60 * (attempt + 1))
            continue
        r.raise_for_status()
    d = r.json()["daily"]
    df = pd.DataFrame(
        {
            "date": pd.to_datetime(d["time"]).date,
            "temp": d[DAILY_VARS[0]],
            "precip": d[DAILY_VARS[1]],
        }
    )
    cache.mkdir(parents=True, exist_ok=True)
    df.to_parquet(path, index=False)
    return df


def doy_climatology(daily: pd.DataFrame) -> pd.DataFrame:
    """Smoothed day-of-year means (1..365; 29 Feb folded into 28 Feb) of temp and precip."""
    d = pd.to_datetime(daily["date"])
    doy = d.dt.dayofyear - ((d.dt.is_leap_year) & (d.dt.dayofyear > 59)).astype(int)
    clim = daily.assign(doy=doy.clip(upper=365)).groupby("doy")[["temp", "precip"]].mean()
    clim = clim.reindex(range(1, 366)).interpolate(limit_direction="both")
    half = SMOOTH_DAYS // 2
    padded = pd.concat([clim.iloc[-half:], clim, clim.iloc[:half]])
    smooth = padded.rolling(SMOOTH_DAYS, center=True).mean().iloc[half:-half]
    smooth.index = clim.index
    return smooth


def monthly_normals(daily: pd.DataFrame) -> pd.DataFrame:
    """Monthly mean temperature and mean monthly precipitation total (12 rows)."""
    d = daily.assign(date=pd.to_datetime(daily["date"]))
    d["year"], d["month"] = d.date.dt.year, d.date.dt.month
    t = d.groupby("month")["temp"].mean()
    p = d.groupby(["year", "month"])["precip"].sum().groupby("month").mean()
    return pd.DataFrame({"temp": t, "precip": p})


def koppen(temp: list[float], precip: list[float], lat: float) -> str:
    """Köppen-Geiger class from 12 monthly means (°C) and totals (mm), Beck et al. (2018) rules."""
    t, p = np.asarray(temp, float), np.asarray(precip, float)
    mat, map_ = t.mean(), p.sum()
    thot, tcold = t.max(), t.min()
    tmon10 = int((t > 10).sum())
    summer = np.zeros(12, bool)
    summer[3:9] = True  # Apr-Sep
    if lat < 0:
        summer = ~summer
    ps, pw = p[summer], p[~summer]
    if map_ > 0 and pw.sum() > 0.7 * map_:
        pth = 2 * mat
    elif map_ > 0 and ps.sum() > 0.7 * map_:
        pth = 2 * mat + 28
    else:
        pth = 2 * mat + 14

    if thot <= 10:
        return "ET" if thot > 0 else "EF"
    if map_ < 10 * pth:
        return ("BW" if map_ < 5 * pth else "BS") + ("h" if mat >= 18 else "k")
    if tcold >= 18:
        pdry = p.min()
        if pdry >= 60:
            return "Af"
        return "Am" if pdry >= 100 - map_ / 25 else "Aw"
    psdry, pwdry, pswet, pwwet = ps.min(), pw.min(), ps.max(), pw.max()
    is_s = psdry < 40 and psdry < pwwet / 3
    is_w = pwdry < pswet / 10
    if is_s and is_w:
        second = "s" if psdry < pwdry else "w"
    else:
        second = "s" if is_s else "w" if is_w else "f"
    if thot >= 22:
        third = "a"
    elif tmon10 >= 4:
        third = "b"
    elif tcold <= 0 and tcold < -38:
        third = "d"  # only reachable for D climates
    else:
        third = "c"
    return ("C" if tcold > 0 else "D") + second + third


def weekly_point_weather(
    daily: pd.DataFrame, clim: pd.DataFrame, weeks: list[dt.date]
) -> pd.DataFrame:
    """Weekly mean temperature / precipitation total, climatology and anomaly for one point."""
    d = daily.assign(date=pd.to_datetime(daily["date"]))
    doy = d.date.dt.dayofyear - ((d.date.dt.is_leap_year) & (d.date.dt.dayofyear > 59)).astype(int)
    d["temp_clim"] = clim["temp"].reindex(doy.clip(upper=365)).to_numpy()
    d["precip_clim"] = clim["precip"].reindex(doy.clip(upper=365)).to_numpy()
    d["week"] = (d.date - pd.to_timedelta((d.date.dt.dayofweek + 1) % 7, unit="D")).dt.date
    w = d.groupby("week").agg(
        temp_mean=("temp", "mean"),
        precip_sum=("precip", "sum"),
        temp_clim=("temp_clim", "mean"),
        precip_clim=("precip_clim", "sum"),
        n_days=("temp", "count"),
    )
    w = w[w.n_days == 7].drop(columns="n_days").reindex(weeks)
    w["temp_anom"] = w.temp_mean - w.temp_clim
    w["precip_anom"] = w.precip_sum - w.precip_clim
    return w


def country_weather(points: list[tuple[float, pd.DataFrame]]) -> pd.DataFrame:
    """Population-weighted average of point frames [(weight, weekly_frame), ...]."""
    total = sum(w for w, _ in points)
    out = sum(f * (w / total) for w, f in points)
    return out
