"""Event date rules → weekly calendar covariates.

Every rule yields a daily value in 0..1: 1 on event days for date rules, the population share
on holiday for regional school calendars (openholidays), and index / 100 for OxCGRT.

Weekly variables per country (long format, table calendar_weekly):
  ev_<event_id>   mean daily value over the week's 7 days (0..1); for date rules this is the
                  share of the week covered by the event
  evd_<event_id>  1 if any day in the week has a value > 0, else 0
  public_holidays number of national public holidays in the week (`holidays` package)
For data-driven rules (oxcgrt) weeks not fully covered by the source are NaN (NULL in DuckDB),
not 0.
"""

from __future__ import annotations

import contextlib
import datetime as dt
import re
from collections.abc import Iterable

import holidays as holidays_lib
import pandas as pd
from dateutil.easter import EASTER_ORTHODOX, EASTER_WESTERN, easter
from hijridate import Gregorian, Hijri
from lunardate import LunarDate

from cuffing.config.models import Event, OpenHolidaysRule, ProjectConfig
from cuffing.ingest.external_calendars import ExternalCalendars

WEEKDAYS = ("monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday")


def nth_weekday(year: int, month: int, weekday: str, n: int) -> dt.date:
    wd = WEEKDAYS.index(weekday)
    if n > 0:
        first = dt.date(year, month, 1)
        return first + dt.timedelta(days=(wd - first.weekday()) % 7 + 7 * (n - 1))
    nxt = dt.date(year + month // 12, month % 12 + 1, 1)
    last = nxt - dt.timedelta(days=1)
    return last - dt.timedelta(days=(last.weekday() - wd) % 7)


def rule_dates(event: Event, year: int, country: str | None = None) -> list[dt.date]:
    """Start dates of `event` falling in Gregorian `year` (offset_days applied)."""
    return _start_dates(leaf_rule(event, country), year, country)


def leaf_rule(event: Event, country: str | None):
    """The rule that applies to `country` (resolves by_country); None if there is none."""
    if event.rule.kind == "by_country":
        return event.rule.rules.get(country) if country else None
    return event.rule


def _start_dates(r, year: int, country: str | None) -> list[dt.date]:
    if r is None:
        return []
    match r.kind:
        case "fixed":
            dates = [dt.date(year, r.month, r.day)]
        case "easter_offset":
            method = EASTER_WESTERN if r.church == "western" else EASTER_ORTHODOX
            dates = [easter(year, method)]
        case "nth_weekday":
            dates = [nth_weekday(year, r.month, r.weekday, r.n)]
        case "hijri":
            hy0 = Gregorian(year, 1, 1).to_hijri().year
            dates = [Hijri(hy, r.month, r.day).to_gregorian() for hy in (hy0, hy0 + 1)]
            dates = [dt.date(d.year, d.month, d.day) for d in dates]
        case "chinese_lunar":
            dates = []
            for ly in (year - 1, year):
                with contextlib.suppress(ValueError):  # e.g. day 30 in a 29-day month
                    dates.append(LunarDate(ly, r.month, r.day).to_solar_date())
        case "holidays_lib":
            if country is None:
                return []
            hol = holidays_lib.country_holidays(country, years=year)
            dates = [d for d, name in hol.items() if r.name.lower() in name.lower()]
        case "explicit":
            dates = list(r.dates)
        case "todo" | "fixed_range" | "ranges" | "openholidays" | "oxcgrt":
            return []  # range-valued rules: see daily_values
        case _:
            raise ValueError(f"unknown rule kind {r.kind}")
    shifted = [d + dt.timedelta(days=r.offset_days) for d in dates]
    return sorted(d for d in shifted if d.year == year)


def event_days(
    event: Event, years: Iterable[int], country: str, ext: ExternalCalendars | None = None
) -> list[dt.date]:
    """Days with a value > 0."""
    vals = daily_values(event, years, country, ext)
    return sorted(d for d, v in vals.items() if v > 0)


def _span(start: dt.date, end: dt.date) -> list[dt.date]:
    return [start + dt.timedelta(days=i) for i in range((end - start).days + 1)]


def daily_values(
    event: Event, years: Iterable[int], country: str, ext: ExternalCalendars | None = None
) -> dict[dt.date, float]:
    """Daily event value (0..1) for `country` over `years`."""
    r = leaf_rule(event, country)
    years = list(years)
    vals: dict[dt.date, float] = {}
    if r is None or r.kind == "todo":
        return vals
    shift = dt.timedelta(days=r.offset_days)
    match r.kind:
        case "fixed_range":
            for y in years:
                start = dt.date(y, r.start.month, r.start.day)
                end = dt.date(y, r.end.month, r.end.day)
                if end < start:
                    end = dt.date(y + 1, r.end.month, r.end.day)
                vals.update(dict.fromkeys(_span(start + shift, end + shift), 1.0))
        case "ranges":
            for start, end in r.ranges:
                if start.year not in years:
                    continue
                vals.update(dict.fromkeys(_span(start + shift, end + shift), 1.0))
        case "openholidays":
            if ext is None:
                raise ValueError(f"event {event.id}: openholidays rule needs ExternalCalendars")
            entries = ext.school_holidays(country, range(min(years), max(years) + 1))
            vals = {d + shift: v for d, v in openholidays_values(r, entries).items()}
        case "oxcgrt":
            if ext is None:
                raise ValueError(f"event {event.id}: oxcgrt rule needs ExternalCalendars")
            s = ext.stringency(country, r.index).dropna() / 100.0
            vals = {d + shift: float(v) for d, v in s.items()}
        case _:
            for y in years:
                for start in _start_dates(r, y, country):
                    days = _span(start, start + dt.timedelta(days=event.duration_days - 1))
                    vals.update(dict.fromkeys(days, 1.0))
    return vals


def openholidays_values(rule: OpenHolidaysRule, entries: list[dict]) -> dict[dt.date, float]:
    """Population share on holiday per day, from OpenHolidays school-holiday entries."""
    pattern = re.compile(rule.name_pattern, re.IGNORECASE)
    units = rule.weights or {"_all": 1.0}
    on: dict[str, set[dt.date]] = {u: set() for u in units}
    for e in entries:
        name = " ".join(n["text"] for n in e.get("name", []))
        groups = {g["code"] for g in e.get("groups", [])}
        if not pattern.search(name) or set(e.get("tags", [])) & set(rule.exclude_tags):
            continue
        if groups & set(rule.exclude_groups):
            continue
        codes = {s["code"] for s in e.get("subdivisions", [])} | groups
        days = _span(dt.date.fromisoformat(e["startDate"]), dt.date.fromisoformat(e["endDate"]))
        for u in units:
            if u == "_all" or e.get("nationwide") or u in codes:
                on[u].update(days)
    out: dict[dt.date, float] = {}
    for u, days in on.items():
        for d in days:
            out[d] = out.get(d, 0.0) + units[u]
    return {d: min(v, 1.0) for d, v in out.items()}


def weekly_calendar(
    cfg: ProjectConfig, weeks: list[dt.date], ext: ExternalCalendars | None = None
) -> pd.DataFrame:
    """Long frame (country, week, variable, value) for every configured country and event."""
    years = range(weeks[0].year - 1, weeks[-1].year + 2)
    week_index = pd.DatetimeIndex(weeks)
    iso2s = list(cfg.countries.by_iso2())
    frames = []
    for c in iso2s:
        cols: dict[str, pd.Series] = {}
        for e in cfg.events.events:
            if c not in e.scope(iso2s) or leaf_rule(e, c) is None or e.rule.kind == "todo":
                continue
            daily = pd.Series(daily_values(e, years, c, ext), dtype=float)
            daily.index = pd.DatetimeIndex(daily.index)
            cols[f"ev_{e.id}"] = _days_per_week(daily.index, week_index, daily) / 7.0
            active = _days_per_week(daily.index[daily.to_numpy() > 0], week_index)
            cols[f"evd_{e.id}"] = (active > 0).astype(float)
            if leaf_rule(e, c).kind == "oxcgrt":
                covered = _days_per_week(daily.index, week_index) == 7
                cols[f"ev_{e.id}"] = cols[f"ev_{e.id}"].where(covered)
                cols[f"evd_{e.id}"] = cols[f"evd_{e.id}"].where(covered)
        hol = holidays_lib.country_holidays(c, years=list(years))
        cols["public_holidays"] = _days_per_week(pd.DatetimeIndex(list(hol)), week_index)
        wide = pd.DataFrame(cols, index=week_index)
        long = wide.reset_index(names="week").melt(id_vars="week", var_name="variable")
        long.insert(0, "country", c)
        frames.append(long)
    out = pd.concat(frames, ignore_index=True)
    out["week"] = out["week"].dt.date
    return out


def _days_per_week(
    days: pd.DatetimeIndex, week_index: pd.DatetimeIndex, weights: pd.Series | None = None
) -> pd.Series:
    """Number of `days` (or the sum of their `weights`) within each Sunday-start week."""
    starts = days - pd.to_timedelta((days.dayofweek + 1) % 7, unit="D")
    values = weights.to_numpy() if weights is not None else 1.0
    counts = pd.Series(values, index=starts).groupby(level=0).sum()
    return counts.reindex(week_index, fill_value=0).astype(float)


def store_calendar(con, frame: pd.DataFrame) -> int:
    con.execute("DELETE FROM calendar_weekly")
    con.register("cal_df", frame)
    con.execute(
        "INSERT INTO calendar_weekly SELECT country, week, variable, "
        "CASE WHEN isnan(value) THEN NULL ELSE value END FROM cal_df"
    )
    con.unregister("cal_df")
    return len(frame)
