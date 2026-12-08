"""DuckDB connection, schema setup and the append-only raw_pulls access layer."""

from __future__ import annotations

import datetime as dt
import hashlib
import json
import uuid
from importlib import resources
from pathlib import Path
from typing import Any

import duckdb

SCHEMA_VERSION = 6
TABLES = (
    "schema_meta",
    "raw_pulls",
    "pull_plan",
    "series",
    "series_agg",
    "flags",
    "country_geography",
    "weather_weekly",
    "daylight_weekly",
    "calendar_weekly",
)

# Statements that bring a database from version N-1 to N. schema.sql always describes the
# latest version, so on a fresh database these are no-ops.
MIGRATIONS: dict[int, list[str]] = {
    2: [
        "ALTER TABLE series ADD COLUMN IF NOT EXISTS kind VARCHAR",
        "ALTER TABLE series ADD COLUMN IF NOT EXISTS term VARCHAR",
    ],
    3: ["ALTER TABLE country_geography ADD COLUMN IF NOT EXISTS timezone VARCHAR"],
    4: ["ALTER TABLE calendar_weekly ALTER COLUMN value DROP NOT NULL"],
    5: [],  # Phase 2 tables: created by schema.sql (CREATE TABLE IF NOT EXISTS)
    6: [  # Phase 2 amendment 1: primary amplitude test, secondary F_s test
        "ALTER TABLE seasonality ADD COLUMN IF NOT EXISTS log_amplitude DOUBLE",
        "ALTER TABLE seasonality ADD COLUMN IF NOT EXISTS p_noise DOUBLE",
        "ALTER TABLE seasonality ADD COLUMN IF NOT EXISTS q_noise DOUBLE",
        "ALTER TABLE seasonality ADD COLUMN IF NOT EXISTS z_fs DOUBLE",
        "ALTER TABLE seasonality ADD COLUMN IF NOT EXISTS p_fs DOUBLE",
        "ALTER TABLE seasonality ADD COLUMN IF NOT EXISTS q_fs DOUBLE",
        "ALTER TABLE seasonality ADD COLUMN IF NOT EXISTS sig_fs BOOLEAN",
        "ALTER TABLE seasonality ADD COLUMN IF NOT EXISTS n_null_fs INTEGER",
        "ALTER TABLE seasonality ADD COLUMN IF NOT EXISTS z_fs_s1 DOUBLE",
        "ALTER TABLE seasonality ADD COLUMN IF NOT EXISTS p_fs_s1 DOUBLE",
        "ALTER TABLE seasonality ADD COLUMN IF NOT EXISTS q_fs_s1 DOUBLE",
        "ALTER TABLE seasonality ADD COLUMN IF NOT EXISTS sig_fs_s1 BOOLEAN",
        "ALTER TABLE seasonality ADD COLUMN IF NOT EXISTS n_null_fs_s1 INTEGER",
        "ALTER TABLE seasonality ADD COLUMN IF NOT EXISTS amp_placebo_p95 DOUBLE",
        "ALTER TABLE seasonality ADD COLUMN IF NOT EXISTS amp_above_p95 BOOLEAN",
    ],
}


def connect(db_path: str | Path) -> duckdb.DuckDBPyConnection:
    db_path = Path(db_path)
    db_path.parent.mkdir(parents=True, exist_ok=True)
    return duckdb.connect(str(db_path))


def init_db(db_path: str | Path) -> list[str]:
    """Create missing tables, apply pending migrations and record the schema version.

    Safe to run repeatedly. Returns the table names present afterwards.
    """
    schema = resources.files("cuffing.db").joinpath("schema.sql").read_text(encoding="utf-8")
    with connect(db_path) as con:
        con.execute(schema)
        current = con.execute("SELECT max(version) FROM schema_meta").fetchone()[0]
        if current is None:
            con.execute("INSERT INTO schema_meta (version) VALUES (?)", [SCHEMA_VERSION])
        else:
            for version in range(current + 1, SCHEMA_VERSION + 1):
                for stmt in MIGRATIONS.get(version, []):
                    con.execute(stmt)
                con.execute("INSERT INTO schema_meta (version) VALUES (?)", [version])
        rows = con.execute(
            "SELECT table_name FROM information_schema.tables WHERE table_schema = 'main'"
        ).fetchall()
    return sorted(r[0] for r in rows)


def schema_version(con: duckdb.DuckDBPyConnection) -> int:
    return con.execute("SELECT max(version) FROM schema_meta").fetchone()[0]


def request_hash(backend: str, params: dict[str, Any], repeat_index: int) -> str:
    """Stable hash identifying one request repetition."""
    canonical = json.dumps(
        {"backend": backend, "params": params, "repeat_index": repeat_index},
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
        default=str,
    )
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def insert_raw_pull(
    con: duckdb.DuckDBPyConnection,
    *,
    backend: str,
    params: dict[str, Any],
    repeat_index: int,
    payload: Any,
    status: str = "ok",
    pulled_at: dt.datetime | None = None,
) -> str:
    """Append one raw API response. Returns the new pull_id.

    Raises duckdb.ConstraintException if this request repetition was already stored.
    There is deliberately no update or delete counterpart.
    """
    pull_id = str(uuid.uuid4())
    con.execute(
        "INSERT INTO raw_pulls VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
        [
            pull_id,
            request_hash(backend, params, repeat_index),
            backend,
            json.dumps(params, sort_keys=True, ensure_ascii=False, default=str),
            repeat_index,
            pulled_at or dt.datetime.now(dt.UTC),
            status,
            None if payload is None else json.dumps(payload, ensure_ascii=False, default=str),
        ],
    )
    return pull_id


def existing_hashes(con: duckdb.DuckDBPyConnection) -> set[str]:
    """Request hashes already stored; used to resume a pull plan."""
    return {r[0] for r in con.execute("SELECT request_hash FROM raw_pulls").fetchall()}
