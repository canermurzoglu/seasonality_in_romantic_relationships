"""Weekly daylight hours (sunrise to sunset) at each country's population centroid (P0-32a)."""

from __future__ import annotations

import datetime as dt
from zoneinfo import ZoneInfo

import pandas as pd
from astral import Observer
from astral.sun import sunrise, sunset


def daylight_hours(lat: float, lon: float, day: dt.date, tz: str) -> float:
    obs, zone = Observer(latitude=lat, longitude=lon), ZoneInfo(tz)
    return (sunset(obs, day, tzinfo=zone) - sunrise(obs, day, tzinfo=zone)).total_seconds() / 3600


def weekly_daylight(lat: float, lon: float, tz: str, weeks: list[dt.date]) -> pd.Series:
    """Mean daylight hours over the 7 days of each Sunday-start week."""
    values = [
        sum(daylight_hours(lat, lon, w + dt.timedelta(days=i), tz) for i in range(7)) / 7
        for w in weeks
    ]
    return pd.Series(values, index=weeks, name="daylight_hours")
