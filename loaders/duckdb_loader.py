"""Load raw NDJSON files into a local DuckDB warehouse (dev, CI, and the
zero-cost fallback once the Snowflake trial ends).

Idempotent: every loaded file is recorded in raw._load_log and skipped on the
next run, and each file is loaded inside its own transaction.
"""

from __future__ import annotations

import json
import logging
from pathlib import Path

import duckdb

from ingestion.storage import Storage
from loaders.contracts import RAW_TABLES, RawTable, as_text

log = logging.getLogger(__name__)


def _ensure_tables(con: duckdb.DuckDBPyConnection, tables: list[RawTable]) -> None:
    con.execute("create schema if not exists raw")
    con.execute(
        """create table if not exists raw._load_log (
               file_key varchar primary key,
               table_name varchar not null,
               row_count integer not null,
               loaded_at_utc timestamp default (now() at time zone 'UTC')
           )"""
    )
    for t in tables:
        cols = ", ".join(f'"{c}" varchar' for c in t.column_names)
        con.execute(f"create table if not exists raw.{t.name} ({cols})")


def _parse(content: str, table: RawTable, source_file: str) -> list[tuple]:
    rows = []
    for line_no, line in enumerate(content.splitlines(), start=1):
        if not line.strip():
            continue
        try:
            rec = json.loads(line)
        except json.JSONDecodeError as exc:
            raise ValueError(f"{source_file}:{line_no} is not valid JSON: {exc}") from None
        rows.append(tuple(as_text(rec.get(k)) for k, _ in table.all_columns) + (source_file,))
    return rows


def load(con: duckdb.DuckDBPyConnection, storage: Storage, tables: list[RawTable] | None = None) -> dict[str, int]:
    tables = tables or list(RAW_TABLES.values())
    _ensure_tables(con, tables)
    loaded = {r[0] for r in con.execute("select file_key from raw._load_log").fetchall()}
    stats: dict[str, int] = {}

    for t in tables:
        placeholders = ", ".join("?" for _ in t.column_names)
        cols = ", ".join(f'"{c}"' for c in t.column_names)
        new_rows = 0
        for key in storage.list_keys(t.prefix):
            if not key.endswith(".ndjson") or key in loaded:
                continue
            rows = _parse(storage.read_text(key), t, key)
            con.execute("begin transaction")
            try:
                if rows:
                    con.executemany(f"insert into raw.{t.name} ({cols}) values ({placeholders})", rows)
                con.execute("insert into raw._load_log (file_key, table_name, row_count) values (?, ?, ?)",
                            [key, t.name, len(rows)])
                con.execute("commit")
            except Exception:
                con.execute("rollback")
                raise
            new_rows += len(rows)
        stats[t.name] = new_rows
        log.info("duckdb raw.%s +%d rows", t.name, new_rows)
    return stats


def connect(path: str | Path) -> duckdb.DuckDBPyConnection:
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    return duckdb.connect(str(path))
