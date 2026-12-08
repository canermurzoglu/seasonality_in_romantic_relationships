"""Country geography from GeoNames cities15000 (CC BY 4.0).

Per country: the population-weighted centroid of all populated places with ≥15,000 inhabitants,
and `n` weather points (largest cities at least 50 km apart). Each weather point is weighted by
the population of all cities nearest to it.
"""

from __future__ import annotations

import io
import re
import zipfile
from pathlib import Path

import numpy as np
import pandas as pd
import requests

GEONAMES_URL = "https://download.geonames.org/export/dump/cities15000.zip"
COLUMNS = [
    "geonameid", "name", "asciiname", "alternatenames", "lat", "lon", "feature_class",
    "feature_code", "country", "cc2", "admin1", "admin2", "admin3", "admin4", "population",
    "elevation", "dem", "timezone", "modified",
]  # fmt: skip
EXCLUDED_CODES = {"PPLX", "PPLH", "PPLQ", "PPLW", "PPLCH"}  # city sections, historical, abandoned
MIN_SEPARATION_KM = 50.0


def download(dest_dir: Path) -> Path:
    dest_dir.mkdir(parents=True, exist_ok=True)
    path = dest_dir / "cities15000.zip"
    if not path.exists():
        r = requests.get(GEONAMES_URL, timeout=120)
        r.raise_for_status()
        path.write_bytes(r.content)
    return path


def load_cities(zip_path: Path, countries: list[str]) -> pd.DataFrame:
    with zipfile.ZipFile(zip_path) as z:
        raw = z.read("cities15000.txt")
    df = pd.read_csv(
        io.BytesIO(raw), sep="\t", header=None, names=COLUMNS, quoting=3, low_memory=False,
        keep_default_na=False, na_values=[""],
    )  # fmt: skip
    df = df[df.country.isin(countries) & (df.feature_class == "P")]
    df = df[~df.feature_code.isin(EXCLUDED_CODES) & (df.population > 0)]
    return df[["country", "name", "lat", "lon", "population", "timezone"]].reset_index(drop=True)


def haversine_km(lat1, lon1, lat2, lon2):
    lat1, lon1, lat2, lon2 = map(np.radians, (lat1, lon1, lat2, lon2))
    a = (
        np.sin((lat2 - lat1) / 2) ** 2
        + np.cos(lat1) * np.cos(lat2) * np.sin((lon2 - lon1) / 2) ** 2
    )
    return 6371.0 * 2 * np.arcsin(np.sqrt(a))


def weighted_centroid(lat, lon, w) -> tuple[float, float]:
    """Population-weighted centroid via the mean of 3-D unit vectors."""
    la, lo = np.radians(lat), np.radians(lon)
    x = np.average(np.cos(la) * np.cos(lo), weights=w)
    y = np.average(np.cos(la) * np.sin(lo), weights=w)
    z = np.average(np.sin(la), weights=w)
    return float(np.degrees(np.arctan2(z, np.hypot(x, y)))), float(np.degrees(np.arctan2(y, x)))


def country_points(cities: pd.DataFrame, n: int) -> pd.DataFrame:
    """Centroid (rank 0) and up to n weather points (rank 1..n) per country."""
    rows = []
    for c, g in cities.groupby("country"):
        g = g.sort_values("population", ascending=False).reset_index(drop=True)
        clat, clon = weighted_centroid(g.lat, g.lon, g.population)
        chosen: list[int] = []
        for i, r in g.iterrows():
            if all(
                haversine_km(r.lat, r.lon, g.lat[j], g.lon[j]) >= MIN_SEPARATION_KM for j in chosen
            ):
                chosen.append(i)
            if len(chosen) == n:
                break
        pts = g.loc[chosen]
        d = np.stack([haversine_km(g.lat, g.lon, p.lat, p.lon) for p in pts.itertuples()], axis=1)
        nearest = d.argmin(axis=1)
        weights = (
            np.bincount(nearest, weights=g.population, minlength=len(pts)) / g.population.sum()
        )
        rows.append([c, 0, "population-weighted centroid", clat, clon, int(g.population.sum()),
                     1.0, g.timezone.iloc[0]])  # fmt: skip
        for rank, (p, w) in enumerate(zip(pts.itertuples(), weights, strict=True), start=1):
            rows.append([c, rank, p.name, p.lat, p.lon, int(p.population), float(w), p.timezone])
    return pd.DataFrame(
        rows,
        columns=["country", "point_rank", "name", "lat", "lon", "population", "weight", "timezone"],
    )


def update_countries_yaml(path: Path, coords: dict[str, tuple[float, float]], source: str):
    """Replace lat/lon/centroid_source per country in countries.yaml, keeping comments.

    Returns a list of (iso2, old_lat, old_lon, new_lat, new_lon).
    """
    text = path.read_text(encoding="utf-8")
    changes = []
    for iso2, (lat, lon) in coords.items():
        block = re.search(rf"^  - iso2: {iso2}\n(?:    .*\n)+", text, re.MULTILINE)
        if not block:
            raise ValueError(f"country {iso2} not found in {path}")
        b = block.group(0)
        old_lat = float(re.search(r"^    lat: (\S+)", b, re.MULTILINE).group(1))
        old_lon = float(re.search(r"^    lon: (\S+)", b, re.MULTILINE).group(1))
        nb = re.sub(r"^    lat: .*$", f"    lat: {lat:.2f}", b, flags=re.MULTILINE)
        nb = re.sub(r"^    lon: .*$", f"    lon: {lon:.2f}", nb, flags=re.MULTILINE)
        nb = re.sub(r"^    centroid_source: .*$", f'    centroid_source: "{source}"', nb,
                    flags=re.MULTILINE)  # fmt: skip
        text = text.replace(b, nb)
        changes.append((iso2, old_lat, old_lon, round(lat, 2), round(lon, 2)))
    path.write_text(text, encoding="utf-8", newline="\n")
    return changes
