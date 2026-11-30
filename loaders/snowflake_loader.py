"""Load raw NDJSON from S3 into Snowflake with COPY INTO (external stage).

Snowflake keeps 64 days of load metadata per table, so re-running COPY INTO
never double-loads a file: the load step is idempotent by design.
Run warehouse/snowflake/setup.sql once before the first load.
"""

from __future__ import annotations

import logging
import os

from loaders.contracts import RAW_TABLES, RawTable

log = logging.getLogger(__name__)

STAGE = os.getenv("SNOWFLAKE_STAGE", "raw.s3_raw_stage")
FILE_FORMAT = os.getenv("SNOWFLAKE_FILE_FORMAT", "raw.ndjson_format")


def create_table_sql(t: RawTable) -> str:
    cols = ",\n    ".join(f"{c} varchar" for c in t.column_names)
    return (
        f"create table if not exists raw.{t.name} (\n    {cols},\n"
        f"    _loaded_at_utc timestamp_ntz default sysdate()\n)"
    )


def copy_into_sql(t: RawTable) -> str:
    # $1 is the parsed JSON object of each NDJSON line.
    selects = ",\n        ".join(f'$1:"{key}"::varchar' for key, _ in t.all_columns)
    target_cols = ", ".join(t.column_names)
    return (
        f"copy into raw.{t.name} ({target_cols})\n"
        f"from (\n    select\n        {selects},\n        metadata$filename\n"
        f"    from @{STAGE}/{t.prefix}\n)\n"
        f"file_format = (format_name = '{FILE_FORMAT}')\n"
        f"pattern = '.*[.]ndjson'\n"
        f"on_error = abort_statement"
    )


def _private_key_der() -> bytes:
    from cryptography.hazmat.primitives import serialization

    pem = os.environ["SNOWFLAKE_PRIVATE_KEY"].replace("\\n", "\n").encode()
    passphrase = os.getenv("SNOWFLAKE_PRIVATE_KEY_PASSPHRASE")
    key = serialization.load_pem_private_key(pem, password=passphrase.encode() if passphrase else None)
    return key.private_bytes(
        encoding=serialization.Encoding.DER,
        format=serialization.PrivateFormat.PKCS8,
        encryption_algorithm=serialization.NoEncryption(),
    )


def connect():
    import snowflake.connector

    return snowflake.connector.connect(
        account=os.environ["SNOWFLAKE_ACCOUNT"],
        user=os.environ["SNOWFLAKE_USER"],
        private_key=_private_key_der(),  # key-pair auth: no passwords in CI
        role=os.getenv("SNOWFLAKE_ROLE", "ENERGY_PIPELINE_ROLE"),
        warehouse=os.getenv("SNOWFLAKE_WAREHOUSE", "ENERGY_WH"),
        database=os.getenv("SNOWFLAKE_DATABASE", "ENERGY_DB"),
        schema="RAW",
        session_parameters={"QUERY_TAG": "asean-energy-pipeline:load"},
    )


def load(tables: list[RawTable] | None = None) -> dict[str, int]:
    tables = tables or list(RAW_TABLES.values())
    stats: dict[str, int] = {}
    with connect() as con, con.cursor() as cur:
        for t in tables:
            cur.execute(create_table_sql(t))
            cur.execute(copy_into_sql(t))
            results = cur.fetchall()
            # One row per file; "Copy executed with 0 files processed." when nothing is new.
            rows = sum(int(r[3]) for r in results if len(r) > 3 and str(r[3]).isdigit())
            stats[t.name] = rows
            log.info("snowflake raw.%s +%d rows from %d file(s)", t.name, rows,
                     sum(1 for r in results if len(r) > 3))
    return stats
