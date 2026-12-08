from __future__ import annotations

import datetime as dt

import numpy as np
import pandas as pd
import pytest

from cuffing.ingest.climate import doy_climatology, koppen, monthly_normals, weekly_point_weather
from cuffing.ingest.daylight import daylight_hours, weekly_daylight
from cuffing.ingest.geography import country_points, update_countries_yaml, weighted_centroid

# Approximate 1991-2020 monthly normals (°C, mm)
NORMALS = {
    "Amsterdam": (52.4, [3.4, 3.6, 6.1, 9.1, 12.7, 15.4, 17.6, 17.4, 14.6, 10.9, 7.0, 4.0],
                  [68, 53, 56, 40, 54, 62, 77, 80, 80, 85, 87, 79], "Cfb"),
    "Cairo": (30.0, [14, 15, 18, 21, 25, 27, 28, 28, 26, 24, 19, 15],
              [5, 4, 4, 1, 0.5, 0, 0, 0, 0, 1, 4, 6], "BWh"),
    "Jakarta": (-6.2, [26.5, 26.6, 27.2, 27.6, 27.9, 27.6, 27.3, 27.6, 27.9, 28, 27.5, 27],
                [300, 300, 210, 150, 120, 90, 60, 50, 60, 110, 140, 220], "Am"),
    "Moscow": (55.8, [-6.5, -6.7, -1, 6.7, 13.2, 17, 19.2, 17, 11.3, 5.6, -1.2, -5.2],
               [53, 44, 39, 37, 61, 77, 84, 82, 68, 71, 55, 52], "Dfb"),
    "Sydney": (-33.9, [23, 23, 22, 19.5, 16.5, 14, 13, 14, 16.5, 18.5, 20, 22],
               [100, 120, 130, 125, 100, 130, 70, 80, 60, 75, 85, 75], "Cfa"),
    "Johannesburg": (-26.2, [20.5, 20, 18.8, 16, 12.8, 10, 10.2, 12.8, 16.5, 18.2, 19.2, 20.2],
                     [125, 90, 90, 50, 15, 5, 5, 6, 25, 75, 110, 120], "Cwb"),
    "Denver": (39.7, [-0.9, 0.2, 4.4, 8.4, 13.6, 19.3, 23.1, 21.9, 17.4, 10.6, 4.2, -0.9],
               [11, 13, 25, 44, 59, 46, 51, 48, 30, 25, 16, 13], "BSk"),
}  # fmt: skip


@pytest.mark.parametrize("city", list(NORMALS))
def test_koppen_known_climates(city):
    lat, t, p, expected = NORMALS[city]
    assert koppen(t, p, lat) == expected


def _daily(start, end, temp_fn, precip=1.0):
    days = pd.date_range(start, end, freq="D")
    return pd.DataFrame({"date": days.date, "temp": [temp_fn(d) for d in days], "precip": precip})


def test_climatology_normals_and_anomalies():
    seasonal = lambda d: 10 + 10 * np.cos(2 * np.pi * (d.dayofyear - 200) / 365.25)  # noqa: E731
    base = _daily("1991-01-01", "2020-12-31", seasonal)
    clim = doy_climatology(base)
    assert len(clim) == 365 and clim.temp.idxmax() in range(190, 210)
    normals = monthly_normals(base)
    assert normals.precip.loc[1] == pytest.approx(31) and normals.temp.idxmax() == 7
    weeks = [dt.date(2024, 1, 7) + dt.timedelta(weeks=i) for i in range(10)]
    warm = _daily("2024-01-01", "2024-03-31", lambda d: seasonal(d) + 2.0)
    w = weekly_point_weather(warm, clim, weeks)
    assert w.temp_anom.mean() == pytest.approx(2.0, abs=0.15)
    assert w.precip_sum.iloc[0] == 7 and w.precip_anom.abs().max() < 1e-9


def test_weighted_centroid_and_points():
    lat, lon = weighted_centroid(np.array([0.0, 0.0]), np.array([0.0, 10.0]), np.array([3, 1]))
    assert lat == pytest.approx(0, abs=1e-9) and lon == pytest.approx(2.5, abs=0.05)
    cities = pd.DataFrame(
        {
            "country": "XX",
            "name": ["Big", "Suburb", "Far", "Small"],
            "lat": [50.0, 50.1, 52.0, 52.05],
            "lon": [10.0, 10.1, 14.0, 14.05],
            "population": [1000, 500, 300, 200],
            "timezone": "Europe/Berlin",
        }
    )
    pts = country_points(cities, n=2)
    w = pts[pts.point_rank > 0].set_index("name")["weight"]
    assert list(w.index) == ["Big", "Far"]  # Suburb is within 50 km of Big
    assert w["Big"] == pytest.approx(1500 / 2000) and w["Far"] == pytest.approx(500 / 2000)


def test_update_countries_yaml_keeps_comments(config_copy):
    from cuffing.config.loader import load_config

    de = load_config(config_copy)[0].countries.by_iso2()["DE"]
    changes = update_countries_yaml(config_copy / "countries.yaml", {"DE": (51.0, 9.9)}, "test src")
    assert changes == [("DE", de.lat, de.lon, 51.0, 9.9)]
    de = load_config(config_copy)[0].countries.by_iso2()["DE"]
    assert (de.lat, de.lon, de.centroid_source) == (51.0, 9.9, "test src")
    text = (config_copy / "countries.yaml").read_text(encoding="utf-8")
    assert '    centroid_source: "test src"' in text and "# Pilot countries." in text


def test_daylight():
    # equinox ~12 h everywhere; Amsterdam midsummer ~16.8 h, Sydney midwinter ~9.9 h
    assert daylight_hours(52.37, 4.9, dt.date(2024, 6, 21), "Europe/Amsterdam") == pytest.approx(
        16.8, abs=0.2
    )
    assert daylight_hours(-33.87, 151.2, dt.date(2024, 6, 21), "Australia/Sydney") == pytest.approx(
        9.9, abs=0.2
    )
    assert daylight_hours(35.6, 136.9, dt.date(2024, 3, 20), "Asia/Tokyo") == pytest.approx(
        12.1, abs=0.2
    )
    s = weekly_daylight(
        52.37, 4.9, "Europe/Amsterdam", [dt.date(2024, 6, 16), dt.date(2024, 12, 15)]
    )
    assert s.iloc[0] > 16.5 and s.iloc[1] < 8
