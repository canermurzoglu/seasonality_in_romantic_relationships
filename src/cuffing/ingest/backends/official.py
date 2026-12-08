"""Google Trends Research API v1beta (trends.googleapis.com).

Observed behaviour: `graph` returns integer values 0-100 normalized to the
largest term in the request, weekly for multi-year ranges (Sunday-start, including the current
incomplete week); `topTopics` returns candidate entities with English titles and MIDs. The API
key is sent in the X-Goog-Api-Key header so it never appears in URLs, logs or exceptions.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

import pandas as pd
import requests
from tenacity import (
    retry,
    retry_if_exception_type,
    stop_after_attempt,
    wait_exponential_jitter,
)

from cuffing.config.models import Settings
from cuffing.ingest.trends_client import (
    AccessDenied,
    Candidate,
    GraphResult,
    NotConfigured,
    QuotaExhausted,
    RateLimiter,
    TopicsResult,
    TransientError,
    to_week_start,
)

DEFAULT_BASE_URL = "https://trends.googleapis.com/trends/v1beta"


class OfficialBackend:
    name = "official"

    def __init__(
        self,
        settings: Settings,
        env: Mapping[str, str],
        session: requests.Session | None = None,
        limiter: RateLimiter | None = None,
    ):
        cfg = settings.backends["official"]
        key = env.get(cfg.env_key or "") if cfg.env_key else None
        if not key:
            raise NotConfigured(f"environment variable {cfg.env_key} is not set (see .env.example)")
        self._key = key
        self.base_url = cfg.base_url or DEFAULT_BASE_URL
        self.session = session or requests.Session()
        self.limiter = limiter or RateLimiter(cfg.requests_per_minute)

    # ------------------------------------------------------------------ parameters

    def graph_params(self, terms: list[str], geo: str, start: str, end: str) -> dict[str, Any]:
        return {
            "method": "graph",
            "terms": list(terms),
            "restrictions.geo": geo,
            "restrictions.startDate": start,
            "restrictions.endDate": end,
        }

    def topics_params(self, query: str, geo: str, start: str, end: str) -> dict[str, Any]:
        return {
            "method": "topTopics",
            "term": query,
            "restrictions.geo": geo,
            "restrictions.startDate": start,
            "restrictions.endDate": end,
        }

    # ------------------------------------------------------------------ calls

    def interest_over_time(self, terms: list[str], geo: str, start: str, end: str) -> GraphResult:
        params = self.graph_params(terms, geo, start, end)
        payload = self._get(params)
        return GraphResult(parse_graph(payload, terms), payload, params)

    def resolve_topic(self, query: str, lang: str, geo: str, start: str, end: str) -> TopicsResult:
        params = self.topics_params(query, geo, start, end)
        payload = self._get(params)
        return TopicsResult(parse_top_topics(payload), payload, params)

    @retry(
        retry=retry_if_exception_type(TransientError),
        wait=wait_exponential_jitter(multiplier=2, max=60),
        stop=stop_after_attempt(5),
        reraise=True,
    )
    def _get(self, params: dict[str, Any]) -> Any:
        method = params["method"]
        query = [(k, v) for k, vals in params.items() if k != "method" for v in _as_list(vals)]
        self.limiter.wait()
        try:
            r = self.session.get(
                f"{self.base_url}/{method}",
                params=query,
                headers={"X-Goog-Api-Key": self._key},
                timeout=60,
            )
        except requests.RequestException as exc:
            raise TransientError(f"network error: {type(exc).__name__}") from None
        if r.status_code == 200:
            return r.json()
        raise classify_error(r.status_code, _safe_json(r))


def classify_error(status: int, body: Any) -> Exception:
    """Map an API error response to the pipeline's error types."""
    err = body.get("error", {}) if isinstance(body, dict) else {}
    message = str(err.get("message", ""))[:300]
    reasons = {d.get("reason") for d in err.get("details", []) if isinstance(d, dict)}
    meta = {}
    for d in err.get("details", []):
        if isinstance(d, dict) and "metadata" in d:
            meta.update(d["metadata"])
    if status == 429:
        unit = str(meta.get("quota_unit", ""))
        if "/d/" in unit or "per day" in message.lower():
            return QuotaExhausted(f"daily quota exhausted: {message}")
        return TransientError(f"rate limited: {message}")
    if status in (401, 403):
        if "API_KEY_IP_ADDRESS_BLOCKED" in reasons:
            return AccessDenied(f"API key IP restriction: {message}")
        return AccessDenied(f"HTTP {status}: {message}")
    if status >= 500:
        return TransientError(f"HTTP {status}: {message}")
    return ValueError(f"HTTP {status}: {message}")


def parse_graph(payload: Any, terms: list[str]) -> pd.DataFrame:
    """Long frame (term, week, value). Lines are matched to requested terms by position.

    The API echoes terms with non-ASCII Latin characters replaced by U+FFFD, so the echo is
    only checked where it can be compared.
    """
    lines = payload.get("lines", []) if isinstance(payload, dict) else []
    if len(lines) != len(terms):
        raise ValueError(f"expected {len(terms)} lines, got {len(lines)}")
    frames = []
    for term, line in zip(terms, lines, strict=True):
        echo = line.get("term", "")
        if "�" not in echo and echo != term:
            raise ValueError(f"line order mismatch: requested {term!r}, got {echo!r}")
        pts = pd.DataFrame(line.get("points", []), columns=["date", "value"])
        pts["term"] = term
        frames.append(pts)
    df = pd.concat(frames, ignore_index=True)
    df["week"] = to_week_start(df["date"])
    df["value"] = df["value"].astype(float)
    return df[["term", "week", "value"]]


def parse_top_topics(payload: Any) -> list[Candidate]:
    items = payload.get("item", []) if isinstance(payload, dict) else []
    return [
        Candidate(
            rank=i,
            title=it.get("title", ""),
            mid=it.get("mid", ""),
            value=float(it.get("value", 0)),
        )
        for i, it in enumerate(items)
        if it.get("mid")
    ]


def _as_list(v: Any) -> list[Any]:
    return list(v) if isinstance(v, list | tuple) else [v]


def _safe_json(r: requests.Response) -> Any:
    try:
        return r.json()
    except ValueError:
        return {}
