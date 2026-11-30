import csv
import json
from datetime import UTC, datetime

import pytest
from conftest import write_run_results

from scripts.export_snapshot import export_snapshot

NOW = datetime(2024, 12, 10, tzinfo=UTC)


def test_writes_all_files_sorted(tiny_snapshot):
    names = sorted(p.name for p in tiny_snapshot.iterdir())
    assert names == ["countries.csv", "fct_generation_yearly.csv", "fuel_types.csv",
                     "mart_country_power_profile_yearly.csv", "mart_energy_prices_monthly.csv", "meta.json"]
    with open(tiny_snapshot / "mart_country_power_profile_yearly.csv", newline="") as fh:
        keys = [(r["country_code"], r["year"]) for r in csv.DictReader(fh)]
    assert keys == [("IDN", "2023"), ("IDN", "2024"), ("SGP", "2023"), ("SGP", "2024")]


def test_meta(tiny_snapshot):
    meta = json.loads((tiny_snapshot / "meta.json").read_text())
    assert meta["source"] == "live"
    assert meta["generated_at_utc"] == "2024-12-10T00:00:00Z"
    assert meta["coverage"] == {"year_min": 2023, "year_max": 2024, "price_month_max": "2024-12-01"}
    assert meta["dbt"]["pass"] == 2 and meta["dbt"]["warn"] == 1 and meta["dbt"]["error"] == 0
    assert meta["dbt"]["generated_at"] == "2024-12-10T06:10:00Z"
    assert {t["table"]: t["rows"] for t in meta["raw_tables"]} == {"ember_generation_yearly": 150, "eia_spot_prices_daily": 30}


def test_dbt_failures_count_as_errors(tiny_warehouse, tmp_path):
    rr = write_run_results(tmp_path / "rr.json", ["pass", "fail", "error", "skipped"])
    meta = export_snapshot(tiny_warehouse, tmp_path / "s", "live", rr, NOW)
    assert meta["dbt"] | {"generated_at": None} == {"generated_at": None, "pass": 1, "warn": 0, "error": 2, "skipped": 1}


def test_missing_run_results_gives_null_dbt(tiny_warehouse, tmp_path):
    meta = export_snapshot(tiny_warehouse, tmp_path / "s", "live", tmp_path / "nope.json", NOW)
    assert meta["dbt"] is None
    assert json.loads((tmp_path / "s" / "meta.json").read_text())["dbt"] is None


def test_rejects_unknown_source(tiny_warehouse, tmp_path):
    with pytest.raises(ValueError):
        export_snapshot(tiny_warehouse, tmp_path / "s", "prod", None, NOW)


def test_export_is_deterministic(tiny_warehouse, tmp_path):
    a = tmp_path / "a"
    b = tmp_path / "b"
    export_snapshot(tiny_warehouse, a, "live", None, NOW)
    export_snapshot(tiny_warehouse, b, "live", None, NOW)
    for f in a.iterdir():
        assert f.read_bytes() == (b / f.name).read_bytes(), f.name


def test_refuses_live_label_on_synthetic_raw_data(tiny_warehouse, tmp_path):
    raw = tmp_path / "raw"
    raw.mkdir()
    (raw / ".synthetic").write_text("written by scripts/run_offline.py\n")
    with pytest.raises(ValueError, match="synthetic"):
        export_snapshot(tiny_warehouse, tmp_path / "s", "live", None, NOW, raw_dir=raw)
    assert export_snapshot(tiny_warehouse, tmp_path / "s", "synthetic", None, NOW, raw_dir=raw)["source"] == "synthetic"
    assert export_snapshot(tiny_warehouse, tmp_path / "s2", "live", None, NOW, raw_dir=tmp_path / "no-marker")["source"] == "live"
