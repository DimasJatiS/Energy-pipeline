import json
from datetime import date

from ingestion.cli import eia_start, ember_start, months_back
from ingestion.writer import raw_key, to_ndjson, write_batch
from loaders import duckdb_loader
from loaders.contracts import RAW_TABLES
from loaders.snowflake_loader import copy_into_sql

# --- extraction windows ---------------------------------------------------------

def test_months_back_crosses_year_boundary():
    assert months_back(date(2026, 2, 15), 3) == "2025-11"
    assert months_back(date(2026, 11, 30), 24) == "2024-11"


def test_windows_incremental_vs_backfill():
    yearly = {"grain": "yearly", "lookback": 5, "backfill_start": "2010"}
    monthly = {"grain": "monthly", "lookback": 24, "backfill_start": "2015-01"}
    today = date(2026, 11, 30)
    assert ember_start(yearly, "incremental", today) == "2021"
    assert ember_start(monthly, "incremental", today) == "2024-11"
    assert ember_start(yearly, "backfill", today) == "2010"
    assert ember_start(yearly, "incremental", today, override="2018") == "2018"
    cfg = {"lookback_days": 45, "backfill_start": "2015-01-01"}
    assert eia_start(cfg, "incremental", today) == "2026-10-16"


# --- landing format -------------------------------------------------------------

def test_raw_key_layout_is_hive_partitioned():
    key = raw_key("ember", "generation_yearly", "IDN", "RUN1", "2026-11-30")
    assert key == "ember/generation_yearly/ingest_date=2026-11-30/IDN__RUN1.ndjson"


def test_ndjson_keeps_payload_and_adds_lineage():
    text = to_ndjson([{"series": "Coal", "value": 1}], run_id="R", ingested_at="2026-11-30 00:00:00")
    row = json.loads(text.splitlines()[0])
    assert row == {"series": "Coal", "value": 1, "_run_id": "R", "_ingested_at_utc": "2026-11-30 00:00:00"}


def test_empty_batch_is_recorded_not_written(storage, manifest):
    assert write_batch(storage, manifest, source="ember", dataset="generation_monthly",
                       partition="IDN", records=[]) is None
    assert manifest.empty == ["ember/generation_monthly/IDN"]
    assert list(storage.list_keys("ember/")) == []


# --- loaders --------------------------------------------------------------------

def _land_two_eia_files(storage, manifest):
    for value in (70.1, 70.2):  # same business key twice = a re-ingested day
        write_batch(storage, manifest, source="eia", dataset="spot_prices_daily", partition="RBRTE",
                    records=[{"period": "2025-01-02", "series": "RBRTE", "value": value,
                              "area-name": "NA", "units": "$/BBL"}])
        manifest.run_id += "x"  # new run => new file


def test_duckdb_loader_is_idempotent(tmp_path, storage, manifest):
    _land_two_eia_files(storage, manifest)
    con = duckdb_loader.connect(tmp_path / "wh.duckdb")
    first = duckdb_loader.load(con, storage)
    second = duckdb_loader.load(con, storage)
    assert first["eia_spot_prices_daily"] == 2
    assert second["eia_spot_prices_daily"] == 0  # already-loaded files are skipped
    row = con.execute("select area_name, value, _source_file from raw.eia_spot_prices_daily limit 1").fetchone()
    assert row[0] == "NA" and row[1] in {"70.1", "70.2"} and row[2].endswith(".ndjson")


def test_snowflake_copy_sql_maps_hyphenated_keys():
    sql = copy_into_sql(RAW_TABLES["eia_spot_prices_daily"])
    assert '$1:"area-name"::varchar' in sql
    assert "metadata$filename" in sql
    assert "@raw.s3_raw_stage/eia/spot_prices_daily/" in sql
