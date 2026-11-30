import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from ingestion.storage import LocalStorage  # noqa: E402
from ingestion.writer import RunManifest, utc_now_str  # noqa: E402


@pytest.fixture
def storage(tmp_path):
    return LocalStorage(tmp_path / "raw")


@pytest.fixture
def manifest(storage):
    return RunManifest(run_id="20261130T000000Z_abc123", started_at_utc=utc_now_str(),
                       mode="incremental", storage_root=storage.uri_root)


# --- dashboard fixtures: a tiny warehouse with the marts' real column layout ---
TINY_WAREHOUSE_SQL = """
create schema reference; create schema marts; create schema raw;
create table reference.countries as select * from (values
    ('IDN', 'Indonesia', 'Timas home market'), ('SGP', 'Singapore', 'Keppel home market'))
    t(country_code, country_name, business_relevance);
create table reference.fuel_types as select * from (values
    ('Coal', 'fossil', false, false, 1), ('Gas', 'fossil', false, false, 2), ('Solar', 'clean', true, true, 8))
    t(fuel_series, fuel_group, is_renewable, is_variable_renewable, display_order);
create table marts.mart_country_power_profile_yearly as
select c.country_code, c.country_name, c.business_relevance, v.year::integer as year,
       v.total::double as total_generation_twh, 1.0::double as generation_growth_pct, 90.0::double as fossil_share_pct,
       v.coal::double as coal_share_pct, v.gas::double as gas_share_pct, 5.0::double as renewable_share_pct,
       2.0::double as wind_solar_share_pct, v.gas_twh::double as gas_generation_twh, 1.0::double as gas_generation_change_twh,
       v.ci::double as carbon_intensity_gco2_per_kwh, 75.0::double as brent_avg_usd_per_bbl,
       2.5::double as henry_hub_avg_usd_per_mmbtu, false as is_price_year_partial
from (values ('SGP', 2023, 58.0, 1.0, 91.0, 53.1, 495.0), ('SGP', 2024, 60.1, 0.9, 91.1, 54.8, 497.0),
             ('IDN', 2023, 500.0, 68.4, 12.0, 60.0, 700.0), ('IDN', 2024, 528.2, 69.4, 11.6, 61.3, null))
     v(country_code, year, total, coal, gas, gas_twh, ci)
join reference.countries c using (country_code);
create table marts.fct_generation_yearly as
select 'IDN' as country_code, 2024 as year, v.fuel_series, v.fuel_group, v.fuel_group = 'clean' as is_renewable,
       v.twh::double as generation_twh, (100 * v.twh / 431.6)::double as share_of_generation_pct,
       v.twh::double as generation_twh_prev_year, 0.0::double as yoy_change_twh, 0.0::double as yoy_change_pct
from (values ('Coal', 'fossil', 366.6), ('Gas', 'fossil', 61.3), ('Solar', 'clean', 3.2), ('Mystery fuel', 'unmapped', 0.5))
     v(fuel_series, fuel_group, twh);
create table marts.mart_energy_prices_monthly as
select v.m::date as month_start, v.brent::double as brent_avg_usd_per_bbl, (v.brent - 4)::double as wti_avg_usd_per_bbl,
       v.hh::double as henry_hub_avg_usd_per_mmbtu, 4.0::double as brent_wti_spread_usd_per_bbl,
       (v.brent - 2)::double as brent_min_usd_per_bbl, (v.brent + 2)::double as brent_max_usd_per_bbl,
       v.days::bigint as brent_trading_days
from (values ('2024-10-01', 75.0, 2.20, 21), ('2024-11-01', 72.0, 2.50, 20), ('2024-12-01', 70.0, 3.10, 5))
     v(m, brent, hh, days);
create table raw._load_log as select * from (values
    ('f1', 'ember_generation_yearly', 100, '2024-12-09 06:00:00'::timestamp),
    ('f2', 'ember_generation_yearly', 50, '2024-12-10 06:00:00'::timestamp),
    ('f3', 'eia_spot_prices_daily', 30, '2024-12-10 06:05:00'::timestamp))
    t(file_key, table_name, row_count, loaded_at_utc);
"""



def write_run_results(path: Path, statuses: list[str]) -> Path:
    import json
    path.write_text(json.dumps({"metadata": {"generated_at": "2024-12-10T06:10:00Z"},
                                "results": [{"status": s} for s in statuses]}))
    return path


@pytest.fixture
def tiny_warehouse(tmp_path):
    import duckdb
    path = tmp_path / "warehouse.duckdb"
    con = duckdb.connect(str(path))
    con.execute(TINY_WAREHOUSE_SQL)
    con.close()
    return path


@pytest.fixture
def tiny_snapshot(tiny_warehouse, tmp_path):
    from datetime import UTC, datetime

    from scripts.export_snapshot import export_snapshot
    out = tmp_path / "snapshot"
    export_snapshot(tiny_warehouse, out, "live", write_run_results(tmp_path / "run_results.json", ["pass", "success", "warn"]),
                    datetime(2024, 12, 10, tzinfo=UTC))
    return out
