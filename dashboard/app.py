"""ASEAN Energy Dashboard (Streamlit). Reads only the committed snapshot in dashboard/snapshot/.

    make dashboard     (uses the committed snapshot; `make snapshot` exports your own, labelled synthetic)
"""

from __future__ import annotations

import os
from pathlib import Path

import charts
import export
import kpis
import pandas as pd
import queries
import streamlit as st

SNAPSHOT_DIR = Path(os.getenv("DASHBOARD_SNAPSHOT_DIR", Path(__file__).parent / "snapshot"))
REPO_URL = "https://github.com/DimasJatiS/Energy-pipeline"
FOCUS = ["SGP", "IDN"]  # Keppel's and Timas Suplindo's home markets come first
EMPTY_SELECTION = "Select at least one country in the sidebar."
FAILING_DBT = "Last dbt build had failing tests — marts may be stale."

st.set_page_config(page_title="ASEAN Energy Dashboard", layout="wide")


@st.cache_resource
def get_con(path: str):
    return queries.connect(Path(path))


def fmt_ts(iso: str) -> str:
    return pd.Timestamp(iso).strftime("%Y-%m-%d %H:%M")


def share_metric(label: str, kpi: tuple[float | None, float | None]) -> None:
    value, delta = kpi
    st.metric(label, "—" if value is None else f"{value:.1f} %",
              None if delta is None else f"{delta:+.1f} pp", delta_color="off", border=True)


def price_metric(label: str, kpi: tuple[float | None, float | None]) -> None:
    value, delta = kpi
    st.metric(label, "—" if value is None else f"${value:.2f}",
              None if delta is None else f"{'+' if delta >= 0 else '-'}${abs(delta):.2f}", border=True)


try:
    meta = queries.get_meta(SNAPSHOT_DIR)
    con = get_con(str(SNAPSHOT_DIR)).cursor()  # one cursor per run: DuckDB connections are not shared across threads
except FileNotFoundError:
    st.error("Dashboard snapshot not found. Run `make transform snapshot` first.")  # no server paths for visitors
    st.stop()

if meta["source"] != "live":
    st.warning("Synthetic test data — not real figures.")
age_days = kpis.snapshot_age_days(meta["generated_at_utc"], pd.Timestamp.now(tz="UTC"))
if age_days > 2:  # spec §4: the cron refreshes daily, so older data means the pipeline stopped
    st.warning(f"Data is {int(age_days)} days old — the daily refresh may have stopped.")

countries = queries.list_countries(con)
countries["rank"] = [FOCUS.index(c) if c in FOCUS else len(FOCUS) for c in countries["country_code"]]
countries = countries.sort_values(["rank", "country_name"])
names = dict(zip(countries["country_code"], countries["country_name"], strict=True))
ordered_codes = countries["country_code"].tolist()
year_min, year_max = meta["coverage"]["year_min"], meta["coverage"]["year_max"]
if year_min is None or year_max is None:
    st.error("Dashboard snapshot has no power-profile rows. Run `make transform snapshot` first.")
    st.stop()

# --- sidebar -------------------------------------------------------------------------------------
st.sidebar.title("ASEAN Energy Dashboard")
picked = st.sidebar.multiselect("Countries", ordered_codes, default=ordered_codes, format_func=names.get)
selected = [c for c in ordered_codes if c in picked]
if year_min < year_max:
    y0, y1 = st.sidebar.slider("Years", year_min, year_max, (max(2015, year_min), year_max))
else:
    y0 = y1 = year_max
st.sidebar.divider()
st.sidebar.markdown(f"**About**  \n[Repository ↗]({REPO_URL}) · [Pipeline runs ↗]({REPO_URL}/actions)")

# --- header --------------------------------------------------------------------------------------
st.title("ASEAN Energy Dashboard")
st.caption("Power mix, gas demand and oil & gas prices for six ASEAN markets.")
dbt = meta.get("dbt")
status = f"Updated {fmt_ts(meta['generated_at_utc'])} UTC · {meta['source']} data"
st.caption(status + (f" · {dbt['pass']} tests passed" if dbt else ""))

price_month_max = meta["coverage"]["price_month_max"]
all_prices = queries.get_prices_monthly(con, *kpis.price_window(year_min, year_max, year_max, price_month_max))
current_month = kpis.current_month(meta["generated_at_utc"])

tab_overview, tab_mix, tab_prices, tab_quality = st.tabs(["Overview", "Power mix", "Oil & gas prices", "Data quality"])

# --- Overview ------------------------------------------------------------------------------------
with tab_overview:
    if not selected:
        st.info(EMPTY_SELECTION)
    else:
        focus_profile = queries.get_power_profile(con, FOCUS, year_min, year_max)
        price_kpi = kpis.price_kpis(all_prices, meta["generated_at_utc"])
        month = kpis.latest_complete_month(all_prices, meta["generated_at_utc"])
        month_label = month.strftime("%b %Y") if month is not None else "latest month"
        c1, c2, c3, c4 = st.columns(4)
        with c1:
            share_metric("Singapore gas share", kpis.profile_kpi(focus_profile, "SGP", "gas_share_pct"))
        with c2:
            share_metric("Indonesia coal share", kpis.profile_kpi(focus_profile, "IDN", "coal_share_pct"))
        with c3:
            price_metric(f"Brent ({month_label})", price_kpi["brent"])
        with c4:
            price_metric(f"Henry Hub ({month_label})", price_kpi["henry_hub"])

        left, right = st.columns([2, 1])
        with left:
            st.altair_chart(charts.gas_share_bar(queries.get_latest_profile(con, selected)), width="stretch")
        with right:
            st.subheader("Why these markets")
            for code in selected:
                with st.container(border=True):
                    st.markdown(f"**{names[code]}**")
                    st.caption(countries.loc[countries.country_code == code, "business_relevance"].iloc[0])

# --- Power mix -----------------------------------------------------------------------------------
with tab_mix:
    if not selected:
        st.info(EMPTY_SELECTION)
    else:
        pick_col, _ = st.columns([1, 3])
        country = pick_col.selectbox("Country", selected, index=selected.index("IDN") if "IDN" in selected else 0,
                                     format_func=names.get)
        profile = queries.get_power_profile(con, selected, y0, y1)
        mix = queries.get_fuel_mix(con, country, y0, y1)
        if mix.empty:
            st.info(f"No generation data for {names[country]} in {y0}–{y1}.")
        else:
            st.altair_chart(charts.fuel_mix_stacked(mix, f"{names[country]}: generation by fuel (TWh)"), width="stretch")
        a, b = st.columns(2)
        with a:
            st.altair_chart(charts.share_lines(profile[profile.country_code == country],
                                               f"{names[country]}: share of generation (%)"), width="stretch")
        with b:
            st.altair_chart(charts.country_lines(profile, "carbon_intensity_gco2_per_kwh", "Carbon intensity (gCO₂/kWh)",
                                                 "gCO₂/kWh"), width="stretch")
        st.altair_chart(charts.country_lines(profile, "gas_generation_twh", "Gas-fired generation (TWh)", "Generation (TWh)"),
                        width="stretch")
        with st.expander("Data table"):
            st.dataframe(profile, hide_index=True)
            st.download_button("Download CSV", export.to_safe_csv(profile), file_name=f"asean_power_profile_{y0}-{y1}.csv",
                               mime="text/csv")

# --- Oil & gas prices ----------------------------------------------------------------------------
with tab_prices:
    prices = queries.get_prices_monthly(con, *kpis.price_window(y0, y1, year_max, price_month_max))
    if prices.empty:
        st.info(f"No price data for {y0}–{y1}.")
    else:
        st.altair_chart(charts.price_lines(prices, {"brent_avg_usd_per_bbl": "Brent", "wti_avg_usd_per_bbl": "WTI"},
                                           "Crude oil: Brent and WTI, monthly average (USD/bbl)", "USD/bbl", current_month),
                        width="stretch")
        a, b = st.columns(2)
        with a:
            st.altair_chart(charts.price_lines(prices, {"henry_hub_avg_usd_per_mmbtu": "Henry Hub"},
                                               "Henry Hub gas, monthly average (USD/MMBtu)", "USD/MMBtu", current_month),
                            width="stretch")
        with b:
            st.altair_chart(charts.spread_bars(prices, current_month), width="stretch")
        st.caption("Monthly averages of daily EIA spot prices. The current month is month to date.")

# --- Data quality --------------------------------------------------------------------------------
with tab_quality:
    if dbt is None:
        st.warning("No dbt run results were exported with this snapshot.")
    else:
        if dbt["error"] > 0:
            st.error(FAILING_DBT)
        else:
            st.success(f"dbt build for this snapshot passed · {fmt_ts(dbt['generated_at'])} UTC")
        q1, q2, q3, q4 = st.columns(4)
        q1.metric("Tests passed", dbt["pass"], border=True)
        q2.metric("Warnings", dbt["warn"], border=True)
        q3.metric("Failed", dbt["error"], border=True)
        q4.metric("Skipped", dbt["skipped"], border=True)
    st.subheader("Raw tables")
    raw = pd.DataFrame(meta["raw_tables"], columns=["table", "rows", "loaded_at_utc"])
    st.dataframe(raw.rename(columns={"table": "Table", "rows": "Rows", "loaded_at_utc": "Last loaded (UTC)"}), hide_index=True)
    cov = meta["coverage"]
    price_to = pd.Timestamp(cov["price_month_max"]).strftime("%b %Y") if cov["price_month_max"] else "—"
    st.caption(f"Coverage: years {cov['year_min']}–{cov['year_max']} · prices to {price_to} · source: {meta['source']}")
    st.markdown("How quality is enforced: dbt tests on grain, ranges, freshness and reconciliation, plus a CI chaos test "
                f"that must fail on corrupted data. [README ↗]({REPO_URL}#data-quality-strategy)")

st.divider()
st.caption("Data: Ember (CC BY 4.0), U.S. EIA (public domain). Built with Python, dbt, DuckDB/Snowflake, GitHub Actions.")
st.caption("Independent portfolio project, not affiliated with Keppel or Timas Suplindo. Company names describe each market's "
           "relevance only. Not investment advice.")
