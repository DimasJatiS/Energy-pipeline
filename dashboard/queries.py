"""Read-only data access for the dashboard. One function per operationId in
docs/superpowers/specs/2026-11-30-energy-dashboard-openapi.yaml.

Data comes from the committed CSV snapshot (scripts/export_snapshot.py). Caller
values are always bound parameters, so the same functions can back an HTTP API
or a chatbot tool later.
"""

from __future__ import annotations

import json
from collections.abc import Sequence
from datetime import date
from pathlib import Path

import duckdb
import pandas as pd

_D, _I, _B, _V = "DOUBLE", "INTEGER", "BOOLEAN", "VARCHAR"
# Declared column types (spec §9 ERD). CSV type sniffing turns an empty file or an
# all-NULL column into VARCHAR, which breaks date filters and number formatting.
SCHEMA: dict[str, dict[str, str]] = {
    "mart_country_power_profile_yearly": {
        "country_code": _V, "country_name": _V, "business_relevance": _V, "year": _I, "total_generation_twh": _D,
        "generation_growth_pct": _D, "fossil_share_pct": _D, "coal_share_pct": _D, "gas_share_pct": _D,
        "renewable_share_pct": _D, "wind_solar_share_pct": _D, "gas_generation_twh": _D, "gas_generation_change_twh": _D,
        "carbon_intensity_gco2_per_kwh": _D, "brent_avg_usd_per_bbl": _D, "henry_hub_avg_usd_per_mmbtu": _D,
        "is_price_year_partial": _B,
    },
    "fct_generation_yearly": {
        "country_code": _V, "year": _I, "fuel_series": _V, "fuel_group": _V, "is_renewable": _B, "generation_twh": _D,
        "share_of_generation_pct": _D, "generation_twh_prev_year": _D, "yoy_change_twh": _D, "yoy_change_pct": _D,
    },
    "mart_energy_prices_monthly": {
        "month_start": "DATE", "brent_avg_usd_per_bbl": _D, "wti_avg_usd_per_bbl": _D, "henry_hub_avg_usd_per_mmbtu": _D,
        "brent_wti_spread_usd_per_bbl": _D, "brent_min_usd_per_bbl": _D, "brent_max_usd_per_bbl": _D,
        "brent_trading_days": "BIGINT",
    },
    "countries": {"country_code": _V, "country_name": _V, "business_relevance": _V},
    "fuel_types": {"fuel_series": _V, "fuel_group": _V, "is_renewable": _B, "is_variable_renewable": _B, "display_order": _I},
}
TABLES = tuple(SCHEMA)
REQUIRED_FILES = tuple(f"{t}.csv" for t in TABLES) + ("meta.json",)


def connect(snapshot_dir: Path) -> duckdb.DuckDBPyConnection:
    missing = [f for f in REQUIRED_FILES if not (Path(snapshot_dir) / f).exists()]
    if missing:
        raise FileNotFoundError(f"missing in {snapshot_dir}: {', '.join(missing)}")
    con = duckdb.connect(":memory:")
    for t in TABLES:
        path = str(Path(snapshot_dir) / f"{t}.csv").replace("'", "''")  # config path, not user input
        types = ", ".join(f"'{c}': '{ty}'" for c, ty in SCHEMA[t].items())  # constants, not input
        con.execute(f"create view {t} as select * from read_csv('{path}', header = true, types = {{{types}}})")
    return con


def get_meta(snapshot_dir: Path) -> dict:
    path = Path(snapshot_dir) / "meta.json"
    if not path.exists():
        raise FileNotFoundError(f"missing in {snapshot_dir}: meta.json")
    return json.loads(path.read_text())


def _check_range(lo, hi) -> None:
    if lo > hi:
        raise ValueError(f"range start {lo} is after end {hi}")


def list_countries(con: duckdb.DuckDBPyConnection) -> pd.DataFrame:
    return con.execute("select country_code, country_name, business_relevance from countries order by country_code").df()


def get_power_profile(con: duckdb.DuckDBPyConnection, countries: Sequence[str], year_from: int, year_to: int) -> pd.DataFrame:
    _check_range(year_from, year_to)
    return con.execute(
        "select * from mart_country_power_profile_yearly"
        " where list_contains($countries::varchar[], country_code) and year between $lo and $hi"
        " order by country_code, year",
        {"countries": list(countries), "lo": year_from, "hi": year_to},
    ).df()


def get_latest_profile(con: duckdb.DuckDBPyConnection, countries: Sequence[str]) -> pd.DataFrame:
    return con.execute(
        "select * from mart_country_power_profile_yearly where list_contains($countries::varchar[], country_code)"
        " qualify year = max(year) over (partition by country_code) order by country_code",
        {"countries": list(countries)},
    ).df()


def get_fuel_mix(con: duckdb.DuckDBPyConnection, country: str, year_from: int, year_to: int) -> pd.DataFrame:
    _check_range(year_from, year_to)
    return con.execute(
        "select g.year, g.fuel_series, g.fuel_group, g.generation_twh, g.share_of_generation_pct,"
        " coalesce(f.display_order, 99) as display_order"
        " from fct_generation_yearly g left join fuel_types f using (fuel_series)"
        " where g.country_code = $country and g.year between $lo and $hi"
        " order by g.year, display_order, g.fuel_series",
        {"country": country, "lo": year_from, "hi": year_to},
    ).df()


def get_prices_monthly(con: duckdb.DuckDBPyConnection, date_from: date, date_to: date) -> pd.DataFrame:
    _check_range(date_from, date_to)
    return con.execute(
        "select * from mart_energy_prices_monthly where month_start between $lo and $hi order by month_start",
        {"lo": date_from, "hi": date_to},
    ).df()
