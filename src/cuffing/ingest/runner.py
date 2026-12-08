"""Executes plan items: calls the backend, stores raw responses and parsed weekly series."""

from __future__ import annotations

import datetime as dt
import json
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path

import duckdb
import pandas as pd

from cuffing.db.connection import existing_hashes, insert_raw_pull
from cuffing.ingest.planner import PURPOSE_ORDER, PlanItem
from cuffing.ingest.trends_client import AccessDenied, QuotaExhausted, TrendsClient, TrendsError


@dataclass
class RunSummary:
    done: Counter = field(default_factory=Counter)
    failed: Counter = field(default_factory=Counter)
    skipped_not_due: int = 0
    stopped: str | None = None

    def __str__(self) -> str:
        parts = [f"done {dict(self.done)}", f"failed {dict(self.failed)}"]
        if self.skipped_not_due:
            parts.append(f"not yet due {self.skipped_not_due}")
        if self.stopped:
            parts.append(f"STOPPED: {self.stopped}")
        return "; ".join(parts)


def plan_day0(con: duckdb.DuckDBPyConnection) -> dt.date | None:
    """Day 0 of the series plan: the local date of the first primary pull."""
    ts = con.execute(
        "SELECT epoch(min(r.pulled_at)) FROM raw_pulls r JOIN pull_plan p USING (request_hash) "
        "WHERE p.purpose = 'primary'"
    ).fetchone()[0]
    return None if ts is None else dt.datetime.fromtimestamp(ts).date()


def requests_today(con: duckdb.DuckDBPyConnection, backend: str, today: dt.date) -> int:
    rows = con.execute(
        "SELECT epoch(pulled_at) FROM raw_pulls WHERE backend = ?", [backend]
    ).fetchall()
    return sum(1 for (ts,) in rows if dt.datetime.fromtimestamp(ts).date() == today)


def run(
    con: duckdb.DuckDBPyConnection,
    backend: TrendsClient,
    items: list[PlanItem],
    weeks: list[dt.date],
    daily_cap: int,
    error_log: Path,
    max_requests: int | None = None,
    today: dt.date | None = None,
    progress=None,
) -> RunSummary:
    """Execute due, not-yet-done items in purpose order. Stops on quota or access errors."""
    today = today or dt.date.today()
    summary = RunSummary()
    done = existing_hashes(con)
    day0 = plan_day0(con)
    rank = {p: i for i, p in enumerate(PURPOSE_ORDER)}
    todo = sorted(
        (it for it in items if it.request_hash not in done), key=lambda x: rank[x.purpose]
    )
    budget = daily_cap - requests_today(con, backend.name, today)
    if max_requests is not None:
        budget = min(budget, max_requests)

    for it in todo:
        due_date = (day0 or today) + dt.timedelta(days=it.scheduled_day)
        if it.scheduled_day > 0 and (day0 is None or today < due_date):
            summary.skipped_not_due += 1
            continue
        if budget <= 0:
            summary.stopped = summary.stopped or "request budget for today reached"
            break
        budget -= 1
        try:
            result = (
                backend.resolve_topic(
                    it.terms[0], it.params.get("lang", ""), it.country, *_months(it)
                )
                if it.method == "topTopics"
                else backend.interest_over_time(list(it.terms), it.country, *_months(it))
            )
        except (QuotaExhausted, AccessDenied) as exc:
            _log_error(error_log, it, exc)
            summary.failed[it.purpose] += 1
            summary.stopped = f"{type(exc).__name__}: {exc}"
            break
        except (TrendsError, ValueError) as exc:
            _log_error(error_log, it, exc)
            summary.failed[it.purpose] += 1
            continue
        payload_empty = it.method == "graph" and result.frame["value"].sum() == 0
        pull_id = insert_raw_pull(
            con,
            backend=backend.name,
            params=it.params,
            repeat_index=it.repeat_index,
            payload=result.payload,
            status="empty" if payload_empty else "ok",
        )
        if it.method == "graph":
            store_series(con, it, result.frame, pull_id, weeks)
        summary.done[it.purpose] += 1
        if progress:
            progress(it, summary)
    return summary


def store_series(
    con: duckdb.DuckDBPyConnection,
    it: PlanItem,
    frame: pd.DataFrame,
    pull_id: str,
    weeks: list[dt.date],
) -> None:
    """Insert parsed weeks, trimmed to the analysis window, one topic per requested term."""
    topic_of = dict(zip(it.terms, it.topic_ids, strict=True))
    df = frame[frame["week"].isin(set(weeks))].copy()
    df["topic"] = df["term"].map(topic_of)
    group = f"{it.purpose}:{'+'.join(it.topic_ids)}" if it.purpose == "bridge" else None
    rows = [
        [it.country, r.topic, r.week, r.value, pull_id, group, it.purpose, r.term]
        for r in df.itertuples(index=False)
    ]
    con.executemany(
        "INSERT INTO series (country, topic, week, value, pull_id, group_id, kind, term) "
        "VALUES (?,?,?,?,?,?,?,?)",
        rows,
    )


def _months(it: PlanItem) -> tuple[str, str]:
    p = it.params
    start = p.get("restrictions.startDate") or p.get("start")
    end = p.get("restrictions.endDate") or p.get("end")
    return start, end


def _log_error(path: Path, it: PlanItem, exc: Exception) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as f:
        f.write(
            json.dumps(
                {
                    "at": dt.datetime.now().astimezone().isoformat(timespec="seconds"),
                    "request_hash": it.request_hash,
                    "purpose": it.purpose,
                    "country": it.country,
                    "topics": list(it.topic_ids),
                    "error": type(exc).__name__,
                    "message": str(exc)[:500],
                },
                ensure_ascii=False,
            )
            + "\n"
        )
