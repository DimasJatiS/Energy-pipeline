from datetime import date

import kpis
import pandas as pd
import pytest
import queries


@pytest.fixture
def con(tiny_snapshot):
    return queries.connect(tiny_snapshot)


def test_connect_reports_missing_files(tiny_snapshot):
    (tiny_snapshot / "mart_energy_prices_monthly.csv").unlink()
    with pytest.raises(FileNotFoundError, match="mart_energy_prices_monthly.csv"):
        queries.connect(tiny_snapshot)


def test_get_meta(tiny_snapshot):
    assert queries.get_meta(tiny_snapshot)["source"] == "live"


def test_csv_types_detected(con):
    profile = queries.get_power_profile(con, ["IDN"], 2023, 2024)
    prices = queries.get_prices_monthly(con, date(2024, 1, 1), date(2024, 12, 31))
    assert pd.api.types.is_integer_dtype(profile["year"])
    assert pd.api.types.is_bool_dtype(profile["is_price_year_partial"])
    assert pd.api.types.is_datetime64_any_dtype(prices["month_start"])


def test_list_countries(con):
    assert queries.list_countries(con)["country_code"].tolist() == ["IDN", "SGP"]


def test_power_profile_filters(con):
    df = queries.get_power_profile(con, ["IDN"], 2023, 2024)
    assert df["country_code"].tolist() == ["IDN", "IDN"] and df["year"].tolist() == [2023, 2024]
    assert queries.get_power_profile(con, ["IDN", "SGP"], 2024, 2024)["country_code"].tolist() == ["IDN", "SGP"]


def test_power_profile_empty_and_hostile_input(con):
    assert queries.get_power_profile(con, [], 2023, 2024).empty
    assert queries.get_power_profile(con, ["IDN'); drop view countries; --"], 2023, 2024).empty
    assert len(queries.list_countries(con)) == 2


def test_ranges_must_be_ordered(con):
    with pytest.raises(ValueError):
        queries.get_power_profile(con, ["IDN"], 2024, 2023)
    with pytest.raises(ValueError):
        queries.get_fuel_mix(con, "IDN", 2024, 2023)
    with pytest.raises(ValueError):
        queries.get_prices_monthly(con, date(2024, 12, 1), date(2024, 1, 1))


def test_latest_profile_keeps_null_metrics(con):
    df = queries.get_latest_profile(con, ["IDN", "SGP"])
    assert df["country_code"].tolist() == ["IDN", "SGP"]
    assert df["year"].tolist() == [2024, 2024]
    assert pd.isna(df.loc[df.country_code == "IDN", "carbon_intensity_gco2_per_kwh"]).all()


def test_fuel_mix_orders_by_seed_and_keeps_unknown_fuel(con):
    df = queries.get_fuel_mix(con, "IDN", 2024, 2024)
    assert list(df.columns) == ["year", "fuel_series", "fuel_group", "generation_twh", "share_of_generation_pct", "display_order"]
    assert df["fuel_series"].tolist() == ["Coal", "Gas", "Solar", "Mystery fuel"]
    assert df["display_order"].tolist()[-1] == 99


def test_prices_window(con):
    df = queries.get_prices_monthly(con, date(2024, 11, 1), date(2024, 12, 31))
    assert [d.date() for d in df["month_start"]] == [date(2024, 11, 1), date(2024, 12, 1)]


def test_profile_kpi(con):
    sgp = queries.get_power_profile(con, ["SGP"], 2023, 2024)
    idn = queries.get_power_profile(con, ["IDN"], 2023, 2024)
    assert kpis.profile_kpi(sgp, "SGP", "gas_share_pct") == pytest.approx((91.1, 0.1))
    assert kpis.profile_kpi(idn, "IDN", "carbon_intensity_gco2_per_kwh") == (None, None)
    assert kpis.profile_kpi(sgp[sgp.year == 2024], "SGP", "gas_share_pct") == (pytest.approx(91.1), None)
    assert kpis.profile_kpi(sgp.iloc[0:0], "SGP", "gas_share_pct") == (None, None)


def test_price_kpis_skip_partial_month(con):
    prices = queries.get_prices_monthly(con, date(2024, 1, 1), date(2024, 12, 31))
    k = kpis.price_kpis(prices, "2024-12-10T00:00:00Z")
    assert k["brent"] == pytest.approx((72.0, -3.0)) and k["henry_hub"] == pytest.approx((2.50, 0.30))
    assert kpis.price_kpis(prices.iloc[0:0], "2024-12-10T00:00:00Z") == {"brent": (None, None), "henry_hub": (None, None)}


def test_month_helpers(con):
    prices = queries.get_prices_monthly(con, date(2024, 1, 1), date(2024, 12, 31))
    assert kpis.current_month("2024-12-10T00:00:00Z") == pd.Timestamp("2024-12-01")
    assert kpis.latest_complete_month(prices, "2024-12-10T00:00:00Z") == pd.Timestamp("2024-11-01")
    assert kpis.latest_complete_month(prices, "2024-10-05T00:00:00Z") is None


def test_price_window_extends_to_latest_prices_at_slider_max():
    assert kpis.price_window(2015, 2025, 2025, "2026-11-01") == (date(2015, 1, 1), date(2026, 11, 30))
    assert kpis.price_window(2015, 2020, 2025, "2026-11-01") == (date(2015, 1, 1), date(2020, 12, 31))
    assert kpis.price_window(2015, 2025, 2025, None) == (date(2015, 1, 1), date(2025, 12, 31))


def test_empty_and_all_null_csvs_keep_declared_types(tiny_snapshot):
    prices = tiny_snapshot / "mart_energy_prices_monthly.csv"
    prices.write_text(prices.read_text().splitlines()[0] + "\n")  # header only
    con = queries.connect(tiny_snapshot)
    assert queries.get_prices_monthly(con, date(2024, 1, 1), date(2024, 12, 31)).empty
    con.execute("create table t as select * from mart_country_power_profile_yearly")
    con.execute("update t set gas_share_pct = null")
    con.execute(f"copy t to '{tiny_snapshot / 'mart_country_power_profile_yearly.csv'}' (header)")
    df = queries.get_power_profile(queries.connect(tiny_snapshot), ["IDN"], 2023, 2024)
    assert pd.api.types.is_float_dtype(df["gas_share_pct"])


def test_snapshot_age_days():
    assert kpis.snapshot_age_days("2024-12-10T00:00:00Z", pd.Timestamp("2024-12-13T12:00:00Z")) == pytest.approx(3.5)
