"""Pydantic models for the YAML files in config/.

Single-file models check their own fields; `ProjectConfig.check()` performs cross-file checks
(anchor exists, placebo count, keyword coverage, event scopes, Google-share flags).
"""

from __future__ import annotations

import datetime as dt
import re
from typing import Annotated, Literal

import holidays
from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

ISO2 = Annotated[str, Field(pattern=r"^[A-Z]{2}$")]
LANG = Annotated[str, Field(pattern=r"^[a-z]{2}$")]
SNAKE_ID = Annotated[str, Field(pattern=r"^[a-z][a-z0-9_]*$")]

BackendName = Literal["official"]
Family = Literal[
    "formation",
    "dissolution",
    "control_climate",
    "control_calendar",
    "placebo",
    "anchor",
]
FAMILIES: tuple[str, ...] = Family.__args__
REQUIRED_FAMILIES = ("formation", "dissolution", "control_climate", "control_calendar")
MIN_PLACEBOS = 15

KOPPEN_RE = re.compile(r"^(A[fmws]|B[WS][hk]|C[sfw][abc]|D[sfw][abcd]|E[TF])$")
MID_RE = re.compile(r"^/(m|g)/[0-9a-z_]+$")
MID_TODO = "TODO"  # not yet resolved: the puller refuses these
MID_NONE = "NONE"  # reviewed, no suitable entity: keyword mode


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


# --------------------------------------------------------------------------- settings.yaml


class Window(StrictModel):
    years: int = Field(5, ge=1, le=20)
    end: dt.date | None = None
    frequency: Literal["weekly"] = "weekly"
    week_start: Literal["sunday", "monday"] = "sunday"

    @property
    def n_weeks(self) -> int:
        return 52 * self.years

    def resolve(self, today: dt.date | None = None) -> tuple[dt.date, dt.date]:
        """Start dates of the first and last complete week of the window.

        The last week is the latest week that has fully ended on or before `end` (or `today`
        when `end` is null). The window always spans exactly `n_weeks` weeks.
        """
        end = self.end or today or dt.date.today()
        first_weekday = 6 if self.week_start == "sunday" else 0  # date.weekday(): Mon=0, Sun=6
        days_into_week = (end.weekday() - first_weekday) % 7
        week_start = end - dt.timedelta(days=days_into_week)
        last = week_start if days_into_week == 6 else week_start - dt.timedelta(weeks=1)
        first = last - dt.timedelta(weeks=self.n_weeks - 1)
        return first, last

    def weeks(self, today: dt.date | None = None) -> list[dt.date]:
        first, _ = self.resolve(today)
        return [first + dt.timedelta(weeks=i) for i in range(self.n_weeks)]

    def request_months(self, today: dt.date | None = None) -> tuple[str, str]:
        """`YYYY-MM` bounds for the Trends API covering every week of the window."""
        first, last = self.resolve(today)
        return first.strftime("%Y-%m"), last.strftime("%Y-%m")


class BackendConfig(StrictModel):
    api: str | None = None
    base_url: str | None = None
    env_key: str | None = None
    requests_per_minute: float = Field(gt=0)
    daily_cap: int = Field(gt=0)


class Quality(StrictModel):
    max_zero_share: float = Field(0.20, ge=0, le=1)
    max_mean_cv: float = Field(0.25, gt=0)
    min_distinct_values: int = Field(10, ge=1)
    min_keyword_entity_r: float = Field(0.5, ge=-1, le=1)
    min_profile_reliability: float = Field(0.5, ge=-1, le=1)
    min_bridge_max: int = Field(10, ge=1, le=100)
    min_google_share_pct: float = Field(80.0, ge=0, le=100)


class RepeatTest(StrictModel):
    countries: list[ISO2] = Field(min_length=1)
    topics: list[SNAKE_ID] = Field(min_length=1)
    day_offsets: list[int] = Field(min_length=1)


class Resolution(StrictModel):
    language_geo: dict[LANG, ISO2]
    min_title_similarity: float = Field(0.8, gt=0, le=1)
    min_languages_agree: int = Field(8, ge=1)


class Climate(StrictModel):
    n_weather_points: int = Field(8, ge=1, le=50)
    climatology_start: dt.date
    climatology_end: dt.date


class Supplementary(StrictModel):
    """One extra topic analysed with the Phase 2 methods (post hoc)."""

    topic: SNAKE_ID
    label: str
    entity_mid: str = Field(pattern=r"^/(m|g)/[0-9a-z_]+$")
    max_pulls: int = Field(5, ge=1)


class Paths(StrictModel):
    data_raw: str
    data_interim: str
    data_processed: str
    data_external: str
    duckdb: str
    results: str


class Settings(StrictModel):
    window: Window
    repeat_pulls: int = Field(5, ge=1)
    repeat_min_days_apart: int = Field(1, ge=0)
    repeat_test: RepeatTest
    anchor_topic: SNAKE_ID
    max_topics_per_request: int = Field(4, ge=1, le=4)
    backend_order: list[BackendName] = Field(min_length=1)
    backends: dict[BackendName, BackendConfig]
    quality: Quality
    resolution: Resolution
    climate: Climate
    supplementary: Supplementary
    paths: Paths

    @field_validator("backend_order")
    @classmethod
    def _unique_backends(cls, v: list[str]) -> list[str]:
        if len(set(v)) != len(v):
            raise ValueError(f"backend_order has duplicates: {v}")
        return v

    @model_validator(mode="after")
    def _backends_configured(self) -> Settings:
        missing = [b for b in self.backend_order if b not in self.backends]
        if missing:
            raise ValueError(f"backend_order lists backends without a config block: {missing}")
        return self


# --------------------------------------------------------------------------- countries.yaml


class Country(StrictModel):
    iso2: ISO2
    name: str
    hemisphere: Literal["N", "S"]
    lat: float = Field(ge=-90, le=90)
    lon: float = Field(ge=-180, le=180)
    centroid_source: str
    languages: list[LANG] = Field(min_length=1)
    koppen: str
    calendar_group: Literal[
        "western_christian", "orthodox_christian", "islamic", "hindu", "east_asian", "other"
    ]
    google_share_pct: float | None = Field(None, ge=0, le=100)
    google_share_flag: Literal["ok", "low", "TODO"]
    google_share_source: str
    notes: str = ""

    @field_validator("iso2")
    @classmethod
    def _supported_by_holidays(cls, v: str) -> str:
        if v not in holidays.list_supported_countries():
            raise ValueError(f"{v} is not supported by the holidays package")
        return v

    @field_validator("koppen")
    @classmethod
    def _koppen(cls, v: str) -> str:
        if not KOPPEN_RE.match(v):
            raise ValueError(f"not a Köppen-Geiger class: {v!r}")
        return v

    @model_validator(mode="after")
    def _consistency(self) -> Country:
        if (self.lat >= 0) != (self.hemisphere == "N"):
            raise ValueError(
                f"{self.iso2}: hemisphere {self.hemisphere} contradicts lat {self.lat}"
            )
        if self.google_share_pct is None and self.google_share_flag != "TODO":
            raise ValueError(f"{self.iso2}: google_share_flag must be TODO when share is missing")
        return self

    @property
    def tropical(self) -> bool:
        return abs(self.lat) < 23.44


class CountriesFile(StrictModel):
    countries: list[Country] = Field(min_length=1)

    @field_validator("countries")
    @classmethod
    def _unique(cls, v: list[Country]) -> list[Country]:
        _require_unique([c.iso2 for c in v], "country iso2")
        return v

    def by_iso2(self) -> dict[str, Country]:
        return {c.iso2: c for c in self.countries}

    def languages(self) -> set[str]:
        return {lang for c in self.countries for lang in c.languages}


# --------------------------------------------------------------------------- topics.yaml


class Topic(StrictModel):
    id: SNAKE_ID
    family: Family
    label: str
    entity_mid: str
    enabled: bool = True
    keywords: dict[LANG, list[str]] = Field(min_length=1)
    notes: str = ""

    @field_validator("entity_mid")
    @classmethod
    def _mid(cls, v: str) -> str:
        if v not in (MID_TODO, MID_NONE) and not MID_RE.match(v):
            raise ValueError(f"entity_mid must be TODO, NONE or a /m/ or /g/ id, got {v!r}")
        return v

    @field_validator("keywords")
    @classmethod
    def _keywords(cls, v: dict[str, list[str]]) -> dict[str, list[str]]:
        for lang, words in v.items():
            if not words or any(not w.strip() for w in words):
                raise ValueError(f"keywords[{lang}] must be a non-empty list of non-empty strings")
        return v

    @property
    def resolved(self) -> bool:
        return self.entity_mid != MID_TODO

    @property
    def mode(self) -> Literal["entity", "keyword", "unresolved"]:
        if self.entity_mid == MID_TODO:
            return "unresolved"
        return "keyword" if self.entity_mid == MID_NONE else "entity"


class TopicsFile(StrictModel):
    topics: list[Topic] = Field(min_length=1)

    @field_validator("topics")
    @classmethod
    def _unique(cls, v: list[Topic]) -> list[Topic]:
        _require_unique([t.id for t in v], "topic id")
        return v

    def by_id(self) -> dict[str, Topic]:
        return {t.id: t for t in self.topics}

    def enabled(self, family: str | None = None) -> list[Topic]:
        return [t for t in self.topics if t.enabled and (family is None or t.family == family)]


# --------------------------------------------------------------------------- events.yaml

Weekday = Literal["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"]


Precision = Literal["exact", "official_regional", "official_national", "typical"]


class _Rule(StrictModel):
    offset_days: int = 0
    # exact: rule-based or official single dates. official_regional / official_national: official
    # school calendars (regional ones population-weighted). typical: recurring approximate dates
    # where no national calendar exists (regional/district variation of about +-2 weeks).
    precision: Precision = "exact"


class MonthDay(StrictModel):
    month: int = Field(ge=1, le=12)
    day: int = Field(ge=1, le=31)

    @model_validator(mode="after")
    def _valid_day(self) -> MonthDay:
        dt.date(2024, self.month, self.day)
        return self


class FixedRule(_Rule):
    kind: Literal["fixed"]
    month: int = Field(ge=1, le=12)
    day: int = Field(ge=1, le=31)

    @model_validator(mode="after")
    def _valid_day(self) -> FixedRule:
        dt.date(2024, self.month, self.day)  # leap year, so 29 Feb is accepted
        return self


class EasterOffsetRule(_Rule):
    kind: Literal["easter_offset"]
    church: Literal["western", "orthodox"] = "western"


class NthWeekdayRule(_Rule):
    kind: Literal["nth_weekday"]
    month: int = Field(ge=1, le=12)
    weekday: Weekday
    n: int

    @field_validator("n")
    @classmethod
    def _n(cls, v: int) -> int:
        if v not in (-1, 1, 2, 3, 4, 5):
            raise ValueError("n must be 1..5, or -1 for the last occurrence")
        return v


class HijriRule(_Rule):
    kind: Literal["hijri"]
    month: int = Field(ge=1, le=12)
    day: int = Field(ge=1, le=30)


class ChineseLunarRule(_Rule):
    kind: Literal["chinese_lunar"]
    month: int = Field(ge=1, le=12)
    day: int = Field(ge=1, le=30)


class HolidaysLibRule(_Rule):
    kind: Literal["holidays_lib"]
    name: str = Field(min_length=1)


class ExplicitRule(_Rule):
    kind: Literal["explicit"]
    dates: list[dt.date] = Field(min_length=1)

    @field_validator("dates")
    @classmethod
    def _sorted_unique(cls, v: list[dt.date]) -> list[dt.date]:
        if v != sorted(set(v)):
            raise ValueError("explicit dates must be sorted and unique")
        return v


class FixedRangeRule(_Rule):
    """Recurring yearly date range, end inclusive; wraps into the next year if end < start."""

    kind: Literal["fixed_range"]
    start: MonthDay
    end: MonthDay


class RangesRule(_Rule):
    """Explicit [start, end] ranges, end inclusive."""

    kind: Literal["ranges"]
    ranges: list[tuple[dt.date, dt.date]] = Field(min_length=1)

    @field_validator("ranges")
    @classmethod
    def _ordered(cls, v: list[tuple[dt.date, dt.date]]) -> list[tuple[dt.date, dt.date]]:
        for (s0, e0), nxt in zip(v, [*v[1:], None], strict=True):
            if e0 < s0:
                raise ValueError(f"range {s0}..{e0} ends before it starts")
            if nxt is not None and nxt[0] <= e0:
                raise ValueError("ranges must be sorted and non-overlapping")
        return v


class OpenHolidaysRule(_Rule):
    """School holidays from the OpenHolidays API whose English name matches `name_pattern`.

    `weights` maps subdivision or group codes to population shares: on each day the event value
    is the summed weight of the units on holiday (nationwide entries cover all units). Without
    weights any matching entry covers the whole country.
    """

    kind: Literal["openholidays"]
    name_pattern: str = Field(min_length=1)
    weights: dict[str, float] = {}
    weights_source: str = ""
    exclude_tags: list[str] = ["Exception"]
    exclude_groups: list[str] = []

    @model_validator(mode="after")
    def _weights(self) -> OpenHolidaysRule:
        if self.weights:
            total = sum(self.weights.values())
            if abs(total - 1) > 0.01:
                raise ValueError(f"openholidays weights sum to {total:.3f}, expected 1")
            if not self.weights_source:
                raise ValueError("openholidays weights need a weights_source")
        return self


class OxcgrtRule(_Rule):
    """Daily national OxCGRT index / 100 as the event value; 0 after the dataset ends."""

    kind: Literal["oxcgrt"]
    index: str = "StringencyIndex"


class TodoRule(_Rule):
    kind: Literal["todo"]
    source: str = Field(min_length=1)


LeafRule = Annotated[
    FixedRule
    | EasterOffsetRule
    | NthWeekdayRule
    | HijriRule
    | ChineseLunarRule
    | HolidaysLibRule
    | ExplicitRule
    | FixedRangeRule
    | RangesRule
    | OpenHolidaysRule
    | OxcgrtRule,
    Field(discriminator="kind"),
]


class ByCountryRule(StrictModel):
    """A different rule per country (one variable per event across countries)."""

    kind: Literal["by_country"]
    rules: dict[ISO2, LeafRule] = Field(min_length=1)


DateRule = Annotated[LeafRule | ByCountryRule | TodoRule, Field(discriminator="kind")]


class Event(StrictModel):
    id: SNAKE_ID
    name: str
    type: Literal["holiday", "religious", "school", "commercial", "shock"]
    countries: Literal["all"] | list[ISO2]
    exclude_countries: list[ISO2] = []
    rule: DateRule
    duration_days: int = Field(1, ge=1, le=60)
    expected_direction: Literal["up", "down", "none", "unknown"] = "unknown"
    topics_affected: list[str] = []
    source: str = ""
    notes: str = ""

    @model_validator(mode="after")
    def _source(self) -> Event:
        if not self.source and self.rule.kind != "todo":
            raise ValueError(f"event {self.id}: `source` is required unless rule.kind is todo")
        return self

    def scope(self, known: list[str]) -> list[str]:
        """ISO2 codes this event applies to, given the configured countries."""
        base = known if self.countries == "all" else self.countries
        return [c for c in base if c not in self.exclude_countries]


class EventsFile(StrictModel):
    events: list[Event]

    @field_validator("events")
    @classmethod
    def _unique(cls, v: list[Event]) -> list[Event]:
        _require_unique([e.id for e in v], "event id")
        return v


# --------------------------------------------------------------------------- cross-file


class ProjectConfig(StrictModel):
    settings: Settings
    countries: CountriesFile
    topics: TopicsFile
    events: EventsFile

    def check(self) -> tuple[list[str], list[str]]:
        """Cross-file consistency. Returns (errors, warnings)."""
        errors: list[str] = []
        warnings: list[str] = []
        topics = self.topics.by_id()
        iso2s = list(self.countries.by_iso2())

        anchor = topics.get(self.settings.anchor_topic)
        if anchor is None:
            errors.append(
                f"settings.anchor_topic '{self.settings.anchor_topic}' not in topics.yaml"
            )
        elif anchor.family != "anchor" or not anchor.enabled:
            errors.append(f"anchor topic '{anchor.id}' must be an enabled topic of family 'anchor'")

        for fam in REQUIRED_FAMILIES:
            if not self.topics.enabled(fam):
                errors.append(f"no enabled topics in required family '{fam}'")
        n_placebo = len(self.topics.enabled("placebo"))
        if n_placebo < MIN_PLACEBOS:
            errors.append(f"{n_placebo} enabled placebo topics, need >= {MIN_PLACEBOS}")

        langs = self.countries.languages()
        for t in self.topics.topics:
            missing = sorted(langs - set(t.keywords))
            if missing:
                msg = f"topic '{t.id}' lacks keyword fallbacks for languages {missing}"
                (errors if t.enabled else warnings).append(msg)
            unused = sorted(set(t.keywords) - langs)
            if unused:
                warnings.append(f"topic '{t.id}' has keywords for unused languages {unused}")

        for e in self.events.events:
            codes = [] if e.countries == "all" else list(e.countries)
            unknown = sorted(set(codes + e.exclude_countries) - set(iso2s))
            if unknown:
                errors.append(f"event '{e.id}' refers to unknown countries {unknown}")
            bad = [x for x in e.topics_affected if x not in topics and x not in FAMILIES]
            if bad:
                errors.append(f"event '{e.id}' topics_affected not a topic id or family: {bad}")
            if e.rule.kind == "by_country":
                scope = e.scope(iso2s)
                missing = sorted(set(scope) - set(e.rule.rules))
                extra = sorted(set(e.rule.rules) - set(scope))
                if missing or extra:
                    errors.append(
                        f"event '{e.id}' by_country rules: missing {missing}, outside scope {extra}"
                    )
            if e.rule.kind == "todo":
                warnings.append(
                    f"event '{e.id}' has no date rule yet (todo: {e.rule.source[:60]}...)"
                )

        threshold = self.settings.quality.min_google_share_pct
        for c in self.countries.countries:
            if c.google_share_pct is None:
                warnings.append(f"{c.iso2}: google_share_pct is TODO")
                continue
            expected = "ok" if c.google_share_pct >= threshold else "low"
            if c.google_share_flag != expected:
                errors.append(
                    f"{c.iso2}: google_share_flag is '{c.google_share_flag}' but share "
                    f"{c.google_share_pct} vs threshold {threshold} implies '{expected}'"
                )

        rt = self.settings.repeat_test
        if unknown := sorted(set(rt.countries) - set(iso2s)):
            errors.append(f"repeat_test.countries not in countries.yaml: {unknown}")
        if unknown := sorted(set(rt.topics) - set(topics)):
            errors.append(f"repeat_test.topics not in topics.yaml: {unknown}")
        res = self.settings.resolution
        if missing := sorted(langs - set(res.language_geo)):
            errors.append(f"resolution.language_geo lacks languages {missing}")
        by_iso2 = self.countries.by_iso2()
        for lang, geo in res.language_geo.items():
            if geo in by_iso2 and lang not in by_iso2[geo].languages:
                errors.append(f"resolution.language_geo: {geo} does not list language {lang}")

        if self.settings.window.end is None:
            warnings.append(
                "window.end is null (rolling); run `cuffing freeze-window` before pulling"
            )

        n_unresolved = sum(not t.resolved for t in self.topics.enabled())
        if n_unresolved:
            warnings.append(
                f"{n_unresolved} enabled topics have entity_mid TODO (run resolve-topics)"
            )
        return errors, warnings


def _require_unique(values: list[str], what: str) -> None:
    dupes = sorted({v for v in values if values.count(v) > 1})
    if dupes:
        raise ValueError(f"duplicate {what}: {dupes}")
