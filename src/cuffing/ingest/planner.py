"""Request planner: turns the config into hashed, de-duplicated plan items.

Purposes (priority order): resolution, primary, bridge, keyword_compare, repeat_test, repeat.
The request hash covers backend + exact API params + repeat_index, never the purpose, so a
repeat-test pull and the later repeat with the same index are the same request.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from typing import Any

import duckdb

from cuffing.config.models import ProjectConfig, Topic
from cuffing.db.connection import existing_hashes, request_hash
from cuffing.ingest.trends_client import TrendsClient

PURPOSE_ORDER = ("resolution", "primary", "bridge", "keyword_compare", "repeat_test", "repeat")
SERIES_PURPOSES = ("primary", "repeat_test", "repeat")  # same request, different repeat_index
RELATIONSHIP_FAMILIES = ("formation", "dissolution")


@dataclass(frozen=True)
class PlanItem:
    purpose: str
    backend: str
    method: str
    country: str
    topic_ids: tuple[str, ...]
    terms: tuple[str, ...]
    params: dict[str, Any] = field(hash=False)
    repeat_index: int = 0
    scheduled_day: int = 0

    @property
    def request_hash(self) -> str:
        return request_hash(self.backend, self.params, self.repeat_index)


class UnresolvedTopicError(ValueError):
    pass


def keyword_expression(topic: Topic, languages: list[str]) -> str:
    """OR-expression of all keyword fallbacks for the given languages (de-duplicated)."""
    seen: list[str] = []
    for lang in languages:
        for kw in topic.keywords.get(lang, []):
            if kw not in seen:
                seen.append(kw)
    if not seen:
        raise UnresolvedTopicError(f"topic {topic.id} has no keywords for {languages}")
    return " + ".join(seen)


def term_for(topic: Topic, languages: list[str]) -> str:
    if topic.mode == "unresolved":
        raise UnresolvedTopicError(
            f"topic {topic.id} has entity_mid TODO; run resolve-topics and apply-resolution first"
        )
    return topic.entity_mid if topic.mode == "entity" else keyword_expression(topic, languages)


def resolution_items(cfg: ProjectConfig, backend: TrendsClient) -> list[PlanItem]:
    start, end = cfg.settings.window.request_months()
    langs = sorted(cfg.countries.languages())
    items = []
    for topic in cfg.topics.enabled():
        for lang in langs:
            geo = cfg.settings.resolution.language_geo[lang]
            query = topic.keywords[lang][0]
            items.append(
                PlanItem(
                    purpose="resolution",
                    backend=backend.name,
                    method="topTopics",
                    country=geo,
                    topic_ids=(topic.id,),
                    terms=(query,),
                    params={**backend.topics_params(query, geo, start, end), "lang": lang},
                )
            )
    return items


def series_items(
    cfg: ProjectConfig, backend: TrendsClient, include_repeats: bool = False
) -> list[PlanItem]:
    s = cfg.settings
    start, end = s.window.request_months()
    anchor = cfg.topics.by_id()[s.anchor_topic]
    topics = cfg.topics.enabled()
    items: list[PlanItem] = []

    def graph(purpose, country, tids, terms, repeat_index=0, day=0):
        return PlanItem(
            purpose=purpose,
            backend=backend.name,
            method="graph",
            country=country,
            topic_ids=tuple(tids),
            terms=tuple(terms),
            params=backend.graph_params(list(terms), country, start, end),
            repeat_index=repeat_index,
            scheduled_day=day,
        )

    for c in cfg.countries.countries:
        terms = {t.id: term_for(t, c.languages) for t in topics}
        primaries = [graph("primary", c.iso2, [t.id], [terms[t.id]]) for t in topics]
        items += primaries

        others = [t for t in topics if t.id != anchor.id]
        size = s.max_topics_per_request
        for i in range(0, len(others), size):
            group = others[i : i + size] + [anchor]
            items.append(
                graph("bridge", c.iso2, [t.id for t in group], [terms[t.id] for t in group])
            )

        for t in topics:
            if t.family in RELATIONSHIP_FAMILIES and t.mode == "entity":
                kw = keyword_expression(t, c.languages)
                items.append(graph("keyword_compare", c.iso2, [t.id], [kw]))

        test_topics = set(s.repeat_test.topics) if c.iso2 in s.repeat_test.countries else set()
        for p in primaries:
            if p.topic_ids[0] in test_topics:
                for day in s.repeat_test.day_offsets:
                    items.append(graph("repeat_test", c.iso2, p.topic_ids, p.terms, day, day))
        if include_repeats:
            for p in primaries:
                for r in range(1, s.repeat_pulls):
                    day = r * max(1, s.repeat_min_days_apart)
                    items.append(graph("repeat", c.iso2, p.topic_ids, p.terms, r, day))

    return dedupe(items)


def dedupe(items: list[PlanItem]) -> list[PlanItem]:
    """Keep the first item per request hash (earlier purposes win)."""
    rank = {p: i for i, p in enumerate(PURPOSE_ORDER)}
    out: dict[str, PlanItem] = {}
    for item in sorted(items, key=lambda x: rank[x.purpose]):
        out.setdefault(item.request_hash, item)
    return list(out.values())


def save_plan(con: duckdb.DuckDBPyConnection, items: list[PlanItem]) -> int:
    """Insert new plan items; existing hashes are left untouched. Returns rows added."""
    before = con.execute("SELECT count(*) FROM pull_plan").fetchone()[0]
    con.executemany(
        "INSERT OR IGNORE INTO pull_plan (request_hash, purpose, backend, method, country, "
        "topic_ids, terms, params, repeat_index, scheduled_day) VALUES (?,?,?,?,?,?,?,?,?,?)",
        [
            [
                it.request_hash,
                it.purpose,
                it.backend,
                it.method,
                it.country,
                list(it.topic_ids),
                list(it.terms),
                json.dumps(it.params, sort_keys=True, ensure_ascii=False),
                it.repeat_index,
                it.scheduled_day,
            ]
            for it in items
        ],
    )
    return con.execute("SELECT count(*) FROM pull_plan").fetchone()[0] - before


def pending(items: list[PlanItem], con: duckdb.DuckDBPyConnection) -> list[PlanItem]:
    """Items whose request hash is not yet in raw_pulls (resumability)."""
    done = existing_hashes(con)
    return [it for it in items if it.request_hash not in done]
