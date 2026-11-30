"""Turn API records into immutable NDJSON files with lineage metadata."""

from __future__ import annotations

import json
import secrets
from dataclasses import asdict, dataclass, field
from datetime import UTC, datetime
from typing import Any

from ingestion.storage import Storage


def new_run_id(now: datetime | None = None) -> str:
    now = now or datetime.now(UTC)
    return f"{now:%Y%m%dT%H%M%SZ}_{secrets.token_hex(3)}"


def utc_now_str(now: datetime | None = None) -> str:
    # Timezone-less UTC string: casts cleanly to TIMESTAMP in both DuckDB and Snowflake.
    now = now or datetime.now(UTC)
    return now.strftime("%Y-%m-%d %H:%M:%S")


def raw_key(source: str, dataset: str, partition: str, run_id: str, ingest_date: str) -> str:
    return f"{source}/{dataset}/ingest_date={ingest_date}/{partition}__{run_id}.ndjson"


def to_ndjson(records: list[dict[str, Any]], *, run_id: str, ingested_at: str) -> str:
    lines = []
    for rec in records:
        row = dict(rec)  # keep the source payload untouched...
        row["_run_id"] = run_id  # ...and add lineage columns with a leading underscore
        row["_ingested_at_utc"] = ingested_at
        lines.append(json.dumps(row, ensure_ascii=False, sort_keys=True))
    return "\n".join(lines) + "\n"


@dataclass
class RunManifest:
    run_id: str
    started_at_utc: str
    mode: str
    storage_root: str
    finished_at_utc: str | None = None
    files: list[dict[str, Any]] = field(default_factory=list)
    empty: list[str] = field(default_factory=list)
    errors: list[dict[str, str]] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return not self.errors

    def to_json(self) -> str:
        return json.dumps(asdict(self) | {"ok": self.ok}, indent=2)


def write_batch(
    storage: Storage,
    manifest: RunManifest,
    *,
    source: str,
    dataset: str,
    partition: str,
    records: list[dict[str, Any]],
) -> str | None:
    task = f"{source}/{dataset}/{partition}"
    if not records:
        manifest.empty.append(task)
        return None
    ingested_at = utc_now_str()
    key = raw_key(source, dataset, partition, manifest.run_id, ingested_at[:10])
    location = storage.write_text(key, to_ndjson(records, run_id=manifest.run_id, ingested_at=ingested_at))
    manifest.files.append({"task": task, "key": key, "location": location, "rows": len(records)})
    return key
