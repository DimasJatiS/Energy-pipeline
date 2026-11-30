# ASEAN Energy Dashboard — PRD & Technical Spec

Status: draft for review · Date: 2026-11-30 · Owner: repo author
Related: [OpenAPI contract](2026-11-30-energy-dashboard-openapi.yaml) · [UI layout](2026-11-30-energy-dashboard-layout.md) · [Plan](../plans/2026-11-30-energy-dashboard.md)

## 1. Problem

The pipeline produces clean, tested marts, but they only live in a local DuckDB file. A recruiter or hiring manager at Keppel or Timas Suplindo will not clone the repo to look at them. The work needs a public, zero-cost page that shows the answers in under two minutes and proves the data is fresh and tested.

## 2. Users

| User | Wants | Time budget |
|---|---|---|
| Recruiter / hiring manager (Keppel, Timas Suplindo) | "Does this person understand our business and ship working data products?" | 1–2 min |
| Repo author in an interview | Walk through the story live: Singapore gas, Indonesia coal, prices, data quality | 5 min |
| Analyst / curious reader | Filter countries and years, download the numbers | open-ended |

## 3. Goals and non-goals

Goals
- G1. Answer the four README questions (gas/coal dependence, gas TWh growth, oil & gas prices, renewables/carbon) within three clicks of landing.
- G2. Show pipeline health: last refresh, live vs synthetic data, dbt test counts, rows per raw table.
- G3. Refresh automatically from the daily pipeline at $0 (Streamlit Community Cloud + GitHub).
- G4. One data-access layer whose contract (the OpenAPI file) can later back an HTTP API or the chatbot's tools unchanged.

Non-goals (v1)
- No chatbot / text-to-SQL (planned as a later tab; the query layer is built for it).
- No direct Snowflake or B2 connection from the dashboard; no secrets in the app.
- No monthly fuel-mix view, no daily price chart, no auth, no writes.
- No HTTP server: the OpenAPI file is a contract for `dashboard/queries.py`, not a running service.

## 4. Success metrics

- First paint on Streamlit Community Cloud < 3 s after warm-up (snapshot is < 1 MB of CSV).
- Snapshot in the repo is never older than 2 days while the cron runs.
- `pytest` covers the export script, every query function and an app smoke test; CI stays green.

## 5. User stories

1. As a recruiter, I land on **Overview** and see four KPI tiles and a ranked gas-share chart without touching a control.
2. As an interviewer's audience, I pick **Indonesia** in **Power mix** and see coal share rising year by year, with TWh by fuel underneath.
3. As an analyst, I narrow countries and years in the sidebar and every chart and table updates; I download the filtered table as CSV.
4. As anyone, I open **Oil & gas prices** and see Brent and WTI together (USD/bbl), Henry Hub separately (USD/MMBtu), and the Brent–WTI spread.
5. As a skeptical engineer, I open **Data quality** and see when the data was refreshed, that it is live (not synthetic), and how many dbt tests passed.

## 6. Functional requirements

Global
- F1. Sidebar filters: `Countries` multiselect (default: all available), `Years` range slider (bounds = data min/max year, default `2015`–max). Filters apply to every tab except Data quality.
- F2. If `meta.source != "live"`, show a top-of-page warning: **"Synthetic test data — not real figures."**
- F3. If the snapshot directory or any required file is missing, show one error with the fix (`make transform snapshot`) and stop rendering.
- F4. No countries selected → one info message per tab: **"Select at least one country in the sidebar."**, no charts.

Overview tab
- F5. KPI tiles (latest Ember year, delta vs previous year): Singapore gas share %, Indonesia coal share %. Price tiles (latest *complete* month, delta vs previous month): Brent USD/bbl, Henry Hub USD/MMBtu. A month is complete when `month_start` < first day of the month of `meta.generated_at_utc`. Missing value → tile shows "—".
- F6. Horizontal bar: gas share % by selected country, latest year, sorted descending.
- F7. Country cards: name + `business_relevance` text from the seed for selected countries.

Power mix tab
- F8. Single `Country` select (options = sidebar selection). Stacked bar: generation TWh by fuel per year, fuel order and colour from `fuel_types.display_order`.
- F9. Line chart: gas, coal and renewable share % over the year range for that country.
- F10. Line chart: gas-fired generation TWh for all selected countries (one line per country).
- F11. Line chart: carbon intensity gCO₂/kWh for all selected countries.
- F12. Table of `mart_country_power_profile_yearly` rows for the selection + CSV download button.

Oil & gas prices tab
- F13. Date range follows the sidebar years (Jan of start year to Dec of end year).
- F14. Line chart Brent + WTI monthly average (USD/bbl). Separate line chart Henry Hub (USD/MMBtu). Never mix units on one axis.
- F15. Bar chart Brent–WTI spread (USD/bbl). The current month is labelled "month to date" in tooltips.

Data quality tab
- F16. Show `generated_at_utc`, `source`, dbt summary (pass / warn / error / skipped and dbt's own `generated_at`), rows and `loaded_at_utc` per raw table, coverage (min/max year, latest price month).
- F17. If dbt `error > 0`, show a red status line: **"Last dbt build had failing tests — marts may be stale."**

## 7. Non-functional requirements

- Python 3.12; app deps only `streamlit>=1.40,<2` and `duckdb>=1.1,<2` (Altair, pandas ship with Streamlit). No other new dependency.
- Read-only. All query functions use bound parameters (`?`), never string-formatted SQL with user input.
- Accessibility: every chart has a title and axis titles with units; colour is never the only carrier (tooltips + legends); palette passes contrast in light and dark theme (see layout doc).
- Cost: $0. Streamlit Community Cloud public app, GitHub-hosted snapshot.

## 8. Architecture

```mermaid
flowchart LR
    P[[pipeline.yml daily]] --> DBT[dbt build on DuckDB]
    DBT --> X[scripts/export_snapshot.py --source live]
    X --> S[(dashboard/snapshot/*.csv + meta.json)]
    S -- git commit by github-actions bot --> GH[(GitHub repo)]
    GH -- auto redeploy --> SC[Streamlit Community Cloud]
    SC --> APP[dashboard/app.py]
    APP --> Q[dashboard/queries.py<br/>DuckDB in-memory over CSV]
    APP --> C[dashboard/charts.py<br/>Altair]
```

- The snapshot is CSV, not Parquet: git delta-compresses text, so daily commits stay small (~tens of KB/day). The daily `meta.json` change also keeps the repo active, which stops GitHub auto-disabling the cron after 60 days.
- The export runs only when the warehouse target is DuckDB. During the Snowflake trial the snapshot stays at the last DuckDB run. Shortcut, documented in the README.
- `make snapshot` defaults to `--source synthetic` so a local demo can never be mislabelled as live; the pipeline passes `--source live`.

### Snapshot contract (`dashboard/snapshot/`)

| File | From | Sort key |
|---|---|---|
| `mart_country_power_profile_yearly.csv` | `marts.mart_country_power_profile_yearly` | `country_code, year` |
| `fct_generation_yearly.csv` | `marts.fct_generation_yearly` | `country_code, year, fuel_series` |
| `mart_energy_prices_monthly.csv` | `marts.mart_energy_prices_monthly` | `month_start` |
| `countries.csv` | `reference.countries` | `country_code` |
| `fuel_types.csv` | `reference.fuel_types` | `display_order` |
| `meta.json` | export run + `transform/target/run_results.json` + `raw._load_log` | — |

`meta.json` shape (also `Meta` in the OpenAPI file):

```json
{
  "generated_at_utc": "2026-11-30T23:40:00Z",
  "source": "live",
  "dbt": {"generated_at": "2026-11-30T23:39:12Z", "pass": 65, "warn": 0, "error": 0, "skipped": 0},
  "raw_tables": [{"table": "eia_spot_prices_daily", "rows": 9019, "loaded_at_utc": "2026-11-30T23:38:55"}],
  "coverage": {"year_min": 2010, "year_max": 2025, "price_month_max": "2026-11-01"}
}
```
`dbt` is `null` when `run_results.json` is missing. `pass` counts dbt statuses `pass` + `success`; `error` counts `error` + `fail`; `skipped` counts `skipped`.

## 9. ERD (dashboard data model)

```mermaid
erDiagram
    countries ||--o{ mart_country_power_profile_yearly : "country_code"
    countries ||--o{ fct_generation_yearly : "country_code"
    fuel_types ||--o{ fct_generation_yearly : "fuel_series"

    countries {
        varchar country_code PK
        varchar country_name
        varchar business_relevance
    }
    fuel_types {
        varchar fuel_series PK
        varchar fuel_group "fossil | clean"
        boolean is_renewable
        boolean is_variable_renewable
        int display_order
    }
    mart_country_power_profile_yearly {
        varchar country_code PK,FK
        int year PK
        varchar country_name
        varchar business_relevance
        double total_generation_twh
        double generation_growth_pct
        double fossil_share_pct
        double coal_share_pct
        double gas_share_pct
        double renewable_share_pct
        double wind_solar_share_pct
        double gas_generation_twh
        double gas_generation_change_twh
        double carbon_intensity_gco2_per_kwh
        double brent_avg_usd_per_bbl
        double henry_hub_avg_usd_per_mmbtu
        boolean is_price_year_partial
    }
    fct_generation_yearly {
        varchar country_code PK,FK
        int year PK
        varchar fuel_series PK,FK
        varchar fuel_group
        boolean is_renewable
        double generation_twh
        double share_of_generation_pct
        double generation_twh_prev_year
        double yoy_change_twh
        double yoy_change_pct
    }
    mart_energy_prices_monthly {
        date month_start PK
        double brent_avg_usd_per_bbl
        double wti_avg_usd_per_bbl
        double henry_hub_avg_usd_per_mmbtu
        double brent_wti_spread_usd_per_bbl
        double brent_min_usd_per_bbl
        double brent_max_usd_per_bbl
        bigint brent_trading_days
    }
```

Grains are already enforced by dbt `unique_combination_of_columns` tests in `transform/models/marts/_marts__models.yml`.

## 10. Data-access contract

`dashboard/queries.py` exposes one function per OpenAPI operation (`operationId` = function name). Arguments map 1:1 to query parameters. Errors: invalid ranges raise `ValueError` (HTTP 400 in the contract); unknown country codes return empty results, not errors.

| operationId | Returns |
|---|---|
| `get_meta(snapshot_dir)` | `dict` (Meta) |
| `list_countries(con)` | DataFrame `country_code, country_name, business_relevance` |
| `get_power_profile(con, countries, year_from, year_to)` | DataFrame, profile rows, sorted `country_code, year` |
| `get_latest_profile(con, countries)` | DataFrame, one row per country at its own max year |
| `get_fuel_mix(con, country, year_from, year_to)` | DataFrame `year, fuel_series, fuel_group, generation_twh, share_of_generation_pct, display_order` |
| `get_prices_monthly(con, date_from, date_to)` | DataFrame, monthly price rows, sorted `month_start` |

## 11. Open questions

- Streamlit Community Cloud needs the repo connected once by the author (manual, 2 minutes). Documented in README.
- Chatbot tab (text-to-SQL over the same views) is a separate spec.
