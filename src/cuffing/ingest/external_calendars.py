"""Cached third-party calendar data: OpenHolidays school holidays and the OxCGRT stringency index.

Files live in data/external/{openholidays,oxcgrt}/ (gitignored); provenance in docs/sources.md.
Downloads happen once; afterwards everything is read from the cache.
"""

from __future__ import annotations

import datetime as dt
import json
from pathlib import Path

import pandas as pd
import requests

OPENHOLIDAYS_URL = "https://openholidaysapi.org/SchoolHolidays"
OXCGRT_URL = (
    "https://raw.githubusercontent.com/OxCGRT/covid-policy-dataset/main/data/"
    "timeseries_indices/OxCGRT_timeseries_{index}_v1.csv"
)
# OxCGRT uses ISO 3166-1 alpha-3 codes. Extend when countries are added.
ISO3 = {
    "AR": "ARG", "AU": "AUS", "BR": "BRA", "DE": "DEU", "EG": "EGY", "GB": "GBR", "ID": "IDN",
    "IN": "IND", "JP": "JPN", "NL": "NLD", "PL": "POL", "TR": "TUR", "US": "USA", "ZA": "ZAF",
}  # fmt: skip


class ExternalCalendars:
    def __init__(self, root: Path, offline: bool = False, timeout: int = 60):
        self.root = Path(root)
        self.offline = offline
        self.timeout = timeout

    def _get(self, url: str, path: Path, params: dict | None = None) -> Path:
        if path.exists():
            return path
        if self.offline:
            raise FileNotFoundError(f"{path} not cached and offline=True")
        resp = requests.get(url, params=params, timeout=self.timeout)
        resp.raise_for_status()
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(resp.content)
        return path

    def school_holidays(self, country: str, years: range) -> list[dict]:
        """All OpenHolidays school-holiday entries for `country` starting in `years`."""
        out: list[dict] = []
        for y in years:
            path = self.root / "openholidays" / f"school_{country}_{y}.json"
            params = {
                "countryIsoCode": country,
                "languageIsoCode": "EN",
                "validFrom": f"{y}-01-01",
                "validTo": f"{y}-12-31",
            }
            entries = json.loads(self._get(OPENHOLIDAYS_URL, path, params).read_text("utf-8"))
            out += [e for e in entries if dt.date.fromisoformat(e["startDate"]).year == y]
        return out

    def stringency(self, country: str, index: str = "StringencyIndex") -> pd.Series:
        """Daily national OxCGRT index (0-100), indexed by date; NaN after the dataset ends."""
        path = self.root / "oxcgrt" / f"OxCGRT_timeseries_{index}_v1.csv"
        df = pd.read_csv(self._get(OXCGRT_URL.format(index=index), path))
        row = df[(df.CountryCode == ISO3[country]) & (df.Jurisdiction == "NAT_TOTAL")]
        if len(row) != 1:
            raise ValueError(f"OxCGRT: expected one national row for {country}, got {len(row)}")
        values = row.drop(columns=[c for c in df.columns if not c[:2].isdigit()]).iloc[0]
        values.index = pd.to_datetime(values.index, format="%d%b%Y").date
        return values.astype(float)
