from __future__ import annotations

import duckdb
import pytest

from cuffing.db.connection import (
    TABLES,
    connect,
    existing_hashes,
    init_db,
    insert_raw_pull,
    request_hash,
)

PARAMS = {"geo": "DE", "topics": ["/m/abc", "/m/anchor"], "start": "2021-10-24"}


def test_init_db_is_idempotent(tmp_path):
    db = tmp_path / "t.duckdb"
    assert set(TABLES) <= set(init_db(db))
    assert set(TABLES) <= set(init_db(db))
    with connect(db) as con:
        assert con.execute("SELECT count(*) FROM schema_meta").fetchone()[0] == 1


def test_request_hash_is_stable_and_distinguishes_repeats():
    reordered = dict(reversed(list(PARAMS.items())))
    assert request_hash("official", PARAMS, 0) == request_hash("official", reordered, 0)
    assert request_hash("official", PARAMS, 0) != request_hash("official", PARAMS, 1)
    assert request_hash("official", PARAMS, 0) != request_hash("other", PARAMS, 0)


def test_raw_pulls_rejects_duplicate_request(tmp_path):
    db = tmp_path / "t.duckdb"
    init_db(db)
    with connect(db) as con:
        insert_raw_pull(con, backend="official", params=PARAMS, repeat_index=0, payload={})
        insert_raw_pull(con, backend="official", params=PARAMS, repeat_index=1, payload={})
        with pytest.raises(duckdb.ConstraintException):
            insert_raw_pull(con, backend="official", params=PARAMS, repeat_index=0, payload={})
        assert len(existing_hashes(con)) == 2


def test_series_requires_existing_pull(tmp_path):
    db = tmp_path / "t.duckdb"
    init_db(db)
    with connect(db) as con, pytest.raises(duckdb.ConstraintException):
        con.execute(
            "INSERT INTO series (country, topic, week, value, pull_id, group_id) "
            "VALUES ('DE', 'divorce', DATE '2024-01-07', 50, "
            "'00000000-0000-0000-0000-000000000000', 'g1')"
        )
