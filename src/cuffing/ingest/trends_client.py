"""Backend-independent interface to search-interest data.

Every backend turns (terms, geo, month range) into a long DataFrame of weekly values and
(query, geo) into a list of candidate Knowledge Graph entities. Backends also expose the exact
request parameters *before* a call, so the planner can hash and de-duplicate requests.
"""

from __future__ import annotations

import time
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from typing import Any, Protocol

import pandas as pd

from cuffing.config.models import Settings


class TrendsError(Exception):
    """Base class for backend errors. Messages never contain credentials."""


class NotConfigured(TrendsError):
    """The backend cannot be used (missing credentials or disabled); try the next one."""


class AccessDenied(TrendsError):
    """Credentials were rejected (e.g. API key IP restriction). Stops the run."""


class QuotaExhausted(TrendsError):
    """The daily quota is used up. Stops the run; resume on a later day."""


class TransientError(TrendsError):
    """Rate limiting or server error worth retrying."""


@dataclass(frozen=True)
class Candidate:
    rank: int
    title: str
    mid: str
    value: float


@dataclass
class GraphResult:
    frame: pd.DataFrame  # columns: term (as requested), week (date), value (float)
    payload: Any
    params: dict[str, Any]


@dataclass
class TopicsResult:
    candidates: list[Candidate]
    payload: Any
    params: dict[str, Any]


class TrendsClient(Protocol):
    name: str

    def graph_params(self, terms: list[str], geo: str, start: str, end: str) -> dict[str, Any]:
        """Exact request parameters (without credentials) for interest_over_time."""

    def topics_params(self, query: str, geo: str, start: str, end: str) -> dict[str, Any]:
        """Exact request parameters (without credentials) for resolve_topic."""

    def interest_over_time(self, terms: list[str], geo: str, start: str, end: str) -> GraphResult:
        """Weekly interest for up to 5 terms (MIDs or keyword expressions); YYYY-MM bounds."""

    def resolve_topic(self, query: str, lang: str, geo: str, start: str, end: str) -> TopicsResult:
        """Candidate entities for a keyword query, best first."""


@dataclass
class RateLimiter:
    """Enforces a minimum interval between calls (requests_per_minute)."""

    requests_per_minute: float
    sleep: Callable[[float], None] = time.sleep
    clock: Callable[[], float] = time.monotonic
    _last: float | None = field(default=None, init=False)

    def wait(self) -> None:
        interval = 60.0 / self.requests_per_minute
        now = self.clock()
        if self._last is not None and (delay := self._last + interval - now) > 0:
            self.sleep(delay)
            now = self.clock()
        self._last = now


def select_backend(settings: Settings, env: Mapping[str, str], **kwargs: Any) -> TrendsClient:
    """First backend in settings.backend_order that is configured."""
    from cuffing.ingest.backends import BACKENDS

    reasons = []
    for name in settings.backend_order:
        try:
            return BACKENDS[name](settings, env, **kwargs)
        except NotConfigured as exc:
            reasons.append(f"{name}: {exc}")
    raise NotConfigured("no usable backend; " + "; ".join(reasons))


def to_week_start(dates: pd.Series) -> pd.Series:
    """Map dates to the Sunday starting their week."""
    d = pd.to_datetime(dates)
    return (d - pd.to_timedelta((d.dt.dayofweek + 1) % 7, unit="D")).dt.date
