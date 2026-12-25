# ASEAN Energy Data Pipeline

**An ELT pipeline for ASEAN power-sector data and oil & gas prices: Python → S3-compatible object storage (Backblaze B2 / AWS S3) → DuckDB → dbt (an optional Snowflake target is written but not yet run), with data-quality gates and a daily GitHub Actions schedule.**

[![ci](https://github.com/DimasJatiS/Energy-pipeline/actions/workflows/ci.yml/badge.svg)](https://github.com/DimasJatiS/Energy-pipeline/actions/workflows/ci.yml) [![pipeline](https://github.com/DimasJatiS/Energy-pipeline/actions/workflows/pipeline.yml/badge.svg)](https://github.com/DimasJatiS/Energy-pipeline/actions/workflows/pipeline.yml)

It answers questions an energy infrastructure company or an oil & gas EPC contractor would ask every week:

| Question | Who cares | Mart |
|---|---|---|
| How dependent is each ASEAN grid on gas and coal, and how fast is that changing? | Gas-fired power producers and retailers (e.g. Keppel's integrated power business in Singapore) | `mart_country_power_profile_yearly` |
| Where is gas-fired generation growing in absolute TWh? That growth needs pipelines, terminals and offshore supply. | Offshore/onshore EPCIC contractors (e.g. Timas Suplindo in Indonesia) | `mart_country_power_profile_yearly.gas_generation_change_twh` |
| What is the oil & gas price backdrop (Brent, WTI, Henry Hub), and is it moving? | Upstream capex and tender pipelines track it | `mart_energy_prices_monthly`, `fct_spot_prices_daily` |
| How quickly are renewables and carbon intensity moving? | Decarbonisation and energy-as-a-service businesses | `mart_country_power_profile_yearly.carbon_intensity_gco2_per_kwh` |

Scope: Indonesia, Singapore, Malaysia, Thailand, Viet Nam and the Philippines. You can add a country in `config/pipeline.yml` without changing any code.

## Findings (real data, Ember + EIA, pulled 2026-11-30)

All numbers come from `marts.mart_country_power_profile_yearly`. Ember's latest year may still be provisional.

```mermaid
xychart-beta
    title "Gas share of electricity generation, 2025 (%)"
    x-axis [Singapore, Thailand, Malaysia, Philippines, Indonesia, "Viet Nam"]
    y-axis "Share of generation (%)" 0 --> 100
    bar [91.1, 61.5, 33.2, 16.4, 11.6, 6.0]
```

```mermaid
xychart-beta
    title "Indonesia: coal share of generation (%)"
    x-axis [2015, 2016, 2017, 2018, 2019, 2020, 2021, 2022, 2023, 2024, 2025]
    y-axis "Coal share (%)" 50 --> 72
    line [53.3, 54.8, 58.0, 59.3, 62.2, 64.6, 64.9, 66.9, 68.4, 68.4, 69.4]
```

| Country (2025) | Gas | Coal | Renewables | gCO₂/kWh | Gas TWh 2015 → 2025 |
|---|---|---|---|---|---|
| Singapore | **91.1 %** | 0.9 % | 5.5 % | 497 | 47.9 → 54.8 (+6.9) |
| Thailand | 61.5 % | 16.7 % | 21.7 % | 526 | 128.5 → 123.3 (−5.2) |
| Malaysia | 33.2 % | 44.5 % | 21.0 % | 601 | 70.0 → 70.4 (+0.4) |
| Philippines | 16.4 % | 55.8 % | 27.0 % | 569 | 18.9 → 21.3 (+2.4) |
| Indonesia | 11.6 % | **69.4 %** | 15.8 % | **705** | 55.7 → 61.3 (+5.7) |
| Viet Nam | 6.0 % | 47.8 % | **46.0 %** | 459 | 48.2 → 19.7 (**−28.5**) |

1. **Singapore runs on gas.** 91 % of generation is gas-fired, and gas output rose from 47.9 to 54.8 TWh over 2015–2025. Gas supply and LNG prices drive the economics of a Singapore power business like Keppel's directly.
2. **Indonesia went further into coal, not out of it.** Coal's share rose from 53 % to 69 % in ten years, making it the most carbon-intensive grid here (705 gCO₂/kWh). Gas generation still grew 5.7 TWh. A coal-to-gas switch at this scale would need pipelines, receiving terminals and offshore supply, which is EPCIC work of the kind Timas Suplindo does.
3. **Viet Nam is the outlier.** Gas generation fell by almost 60 % (48 → 20 TWh) while renewables reached 46 %, the highest share in the region.
4. **Prices cooled after the 2022 spike.** Brent averaged $101/bbl in 2022, then $82.5, $80.5 and $69.1 in 2023–2025. Henry Hub went from $6.45/MMBtu (2022) to $3.52 (2025).

## Dashboard

A Streamlit app (`dashboard/`) over the same marts, with four tabs:

- **Overview**: headline KPIs (Singapore gas share, Indonesia coal share, latest complete month of Brent and Henry Hub) and gas share by country.
- **Power mix**: generation by fuel for one country, share trends, carbon intensity and gas-fired TWh across countries, plus a CSV download.
- **Oil & gas prices**: Brent and WTI (USD/bbl), Henry Hub (USD/MMBtu) and the Brent–WTI spread, monthly.
- **Data quality**: when the data was refreshed, whether it is live, dbt test counts and rows per raw table.

It reads only a small CSV snapshot committed in `dashboard/snapshot/` (< 1 MB), so it needs no database connection and no secrets.

```bash
make dashboard        # http://localhost:8501, uses the committed snapshot
```

To view your own demo run instead, export it with `make snapshot`. The snapshot is labelled `synthetic` and the app shows a warning banner. `git checkout dashboard/snapshot` restores the committed one. A live export (`make snapshot SNAPSHOT_SOURCE=live`) belongs after a real backfill (see "Running it live"). The export refuses `live` when `data/raw` holds the demo's `.synthetic` marker.

**Deploy (free, once):** on [Streamlit Community Cloud](https://share.streamlit.io), create a new app from repo `DimasJatiS/Energy-pipeline`, branch `main`, main file `dashboard/app.py`, Python 3.12.

**Refresh:** after every successful `dbt build` on DuckDB, the daily pipeline exports a new snapshot and commits it, and Streamlit Cloud redeploys automatically. The daily commit also keeps the repo active, so GitHub doesn't disable the cron after 60 days. Shortcut: while the warehouse target is Snowflake, the snapshot is not refreshed and keeps the last DuckDB run.

The design docs are in `docs/superpowers/`: PRD and spec with the ERD, an OpenAPI contract for the query layer, the UI layout, and the implementation plan.

---

## Architecture

```mermaid
flowchart LR
    subgraph Sources
        E[Ember API<br/>generation by fuel,<br/>carbon intensity]
        I[EIA API v2<br/>Brent, WTI,<br/>Henry Hub daily]
    end
    subgraph Extract["Extract (Python)"]
        X[ingestion.cli<br/>retries · pagination ·<br/>schema contract]
    end
    subgraph Lake["S3-compatible storage: Backblaze B2 (raw, immutable)"]
        R[(raw/source/dataset/<br/>ingest_date=YYYY-MM-DD/<br/>*.ndjson + manifests)]
    end
    subgraph WH["DuckDB warehouse"]
        RAW[RAW<br/>untyped text tables]
        STG[staging<br/>typed · de-duplicated]
        INT[intermediate]
        MART[marts]
    end
    E --> X
    I --> X
    X --> R
    R -- "load + _load_log" --> RAW
    RAW -- dbt --> STG --> INT --> MART
    GH[[GitHub Actions cron<br/>06:17 WIB daily]] -. orchestrates .-> X
    GH -.-> RAW
    GH -.-> STG
```

**Extract → Load → Transform**, each step independent and idempotent:

1. **Extract** (`ingestion/`). Calls the Ember and EIA APIs with retries and exponential backoff on 429/5xx, and paginates the EIA responses. Each response is checked against a minimal schema contract, and the records are written unchanged to S3-compatible storage (Backblaze B2 in my deployment) as NDJSON with lineage columns (`_run_id`, `_ingested_at_utc`). Files are append-only. A JSON manifest records every run.
2. **Load** (`loaders/`). The DuckDB loader records every loaded file in a `_load_log` table and loads each file in its own transaction, so a file is never loaded twice. An optional Snowflake loader (`COPY INTO` from an external stage) is included in the code but has not been run against a live Snowflake account.
3. **Transform** (`transform/`, dbt). Staging casts types and keeps the latest version of every business key. Marts compute shares, year-on-year changes, reconciliations and price aggregates. `dbt build` runs the tests node by node, so a failing test **skips every downstream model** and bad data never reaches the marts.

## Data sources

| Source | What | Grain | Auth | Notes |
|---|---|---|---|---|
| [Ember](https://ember-energy.org/data/api) `/v1/electricity-generation/{yearly,monthly}` | Generation by fuel (TWh, % share) | country × period × fuel | free API key | Monthly coverage varies. Countries that don't report monthly (e.g. Indonesia) return 0 rows, which is logged rather than treated as a failure. |
| Ember `/v1/carbon-intensity/yearly` | gCO₂/kWh | country × year | same key | |
| [EIA Open Data v2](https://www.eia.gov/opendata/) `petroleum/pri/spt`, `natural-gas/pri/fut` | Brent (`RBRTE`), WTI (`RWTC`), Henry Hub (`RNGWHHD`) spot | series × trading day | free API key | Max 5,000 rows per page, so responses are paginated |

Check each provider's terms before publishing derived data. Ember publishes open data with attribution, and EIA data is U.S. public-domain.

## Data model

```
raw.*                                    text columns + _run_id, _ingested_at_utc, _source_file
staging.stg_ember__generation_yearly     1 row / country, year, fuel series (latest version)
staging.stg_ember__generation_monthly    1 row / country, month, fuel series
staging.stg_ember__carbon_intensity_yearly
staging.stg_eia__spot_prices_daily       1 row / series, trading day
intermediate.int_generation_yearly_by_fuel   fuel rows only, joined to fuel taxonomy seed
intermediate.int_spot_prices_daily_enriched  joined to benchmark seed (units, plausible bounds)
marts.mart_country_power_profile_yearly  ★ country × year: shares, growth, carbon intensity, prices
marts.fct_generation_yearly / _monthly   fuel-level facts with YoY
marts.fct_spot_prices_daily              prices + 20-day moving average + daily change
marts.mart_energy_prices_monthly         monthly Brent/WTI/Henry Hub + Brent–WTI spread
reference.fuel_types / countries / price_benchmarks   (dbt seeds)
```

Run `make docs` for the full lineage graph.

## Data quality strategy

There are 57 dbt tests plus Python unit tests. Each layer catches a different class of problem:

| Layer | Check | Catches |
|---|---|---|
| Extract | Required-field contract per endpoint (`SourceError: schema drift`) | API renamed/removed a field |
| Extract | Non-2xx after retries, unexpected JSON shape | Expired key, outage, rate limit |
| Raw | Everything stored as text | A bad value can't break the load. It shows up as a test failure instead. |
| Staging | `not_null`, `unique_combination_of_columns` (declared grain) | Missing values, duplicate keys after de-dup |
| Staging | `accepted_range` (generation ≥ 0, share 0–100, intensity 0–1500, price −50–300), `not_in_future`, `accepted_values` | Unit errors, typos, parsing bugs |
| Staging | `try_cast` → `not_null` | Non-numeric values like `"NA"` |
| Staging | `relationships` to seeds (warn) | New Ember fuel series or a new country without reference data |
| Business rules | `assert_fuel_shares_sum_to_100` (±1.5 pp; warn > 0, error > 2) | Dropped or double-counted fuel |
| Business rules | `assert_fuels_reconcile_to_reported_total` (±1 %) | Our fuel totals don't match Ember's own reported total |
| Business rules | `assert_spot_prices_within_plausible_range` (bounds in a seed) | Impossible prices. WTI is allowed to go negative because it really did on 2020-04-20. |
| Freshness | `dbt source freshness` (EIA warn 4 d / error 10 d) | Pipeline silently stopped ingesting |
| CI | **Chaos test**: inject broken records → `dbt build` **must fail** | Tests that never fail |

Try it: `make demo && make chaos`. You'll see 4 failing tests and 26 downstream nodes skipped.

## Quickstart (offline, ~2 minutes, no accounts needed)

```bash
python -m venv .venv && source .venv/bin/activate
make install
make demo        # real ingestion code + fixture HTTP → data/raw → DuckDB → dbt build (71 nodes)
make test        # ruff + pytest
make chaos       # watch the quality gates block bad data
make docs        # lineage graph at http://localhost:8080
```

The fixtures in `tests/fixtures/` are **synthetic** (seeded random, same shape as the real API responses). Use them for testing only, never for analysis.

## Running it live

1. **API keys (free).** Ember: <https://ember-energy.org/data/api>. EIA: <https://www.eia.gov/opendata/register.php>.
   ```bash
   cp .env.example .env   # fill in keys, then: set -a; source .env; set +a
   make backfill          # first time: full history to data/raw
   make load transform    # DuckDB
   make snapshot SNAPSHOT_SOURCE=live   # optional: refresh the dashboard snapshot from real data
   ```
2. **AWS S3.** Create a bucket in `ap-southeast-1`, block public access, and keep default encryption on. Create an IAM user for the pipeline with `infra/aws/pipeline-writer-policy.json` (write access to `raw/` only). Set `STORAGE_BACKEND=s3` and `S3_BUCKET`.
   **No AWS account?** Any S3-compatible store works without code changes. For example **Backblaze B2**: put the B2 keyID and applicationKey in `AWS_ACCESS_KEY_ID` / `AWS_SECRET_ACCESS_KEY`, set `AWS_ENDPOINT_URL_S3=https://s3.<region>.backblazeb2.com` and `AWS_REGION=<region>` (repo variable `S3_ENDPOINT_URL` in Actions), and use the `s3compat://` stage in `setup.sql` section 4b/5b.
3. **Snowflake (optional, untested).** The Snowflake path is written but has not been run against a live account; the daily pipeline runs on DuckDB. Skip this step to stay on DuckDB. Generate a key pair for the service user:
   ```bash
   openssl genrsa 2048 | openssl pkcs8 -topk8 -inform PEM -out rsa_key.p8 -nocrypt
   openssl rsa -in rsa_key.p8 -pubout -out rsa_key.pub
   ```
   Run `warehouse/snowflake/setup.sql` as ACCOUNTADMIN. It creates an XS warehouse with 60 s auto-suspend, a 20-credit resource monitor, a least-privilege role, a `TYPE=SERVICE` user, the storage integration and the stage. Then create the IAM role `snowflake-energy-raw-reader` with `infra/aws/snowflake-reader-policy.json`, plus a trust policy filled in from `DESC INTEGRATION` (`infra/aws/snowflake-trust-policy.json`). Test with `list @s3_raw_stage/ember/;`.
4. **GitHub Actions.**
   - Secrets: `EMBER_API_KEY`, `EIA_API_KEY`, `AWS_ACCESS_KEY_ID`, `AWS_SECRET_ACCESS_KEY`. Only for Snowflake: `SNOWFLAKE_ACCOUNT`, `SNOWFLAKE_PRIVATE_KEY` (paste the whole PEM).
   - Variables: `S3_BUCKET`, `AWS_REGION`, `S3_ENDPOINT_URL` (B2 only, must match the bucket's region), and optionally `WAREHOUSE_TARGET=snowflake`.
   - Run **pipeline → Run workflow → mode: backfill** once. After that the cron runs incrementally every day. If a scheduled run fails, the workflow opens a GitHub issue labelled `pipeline-failure`.

## Cost and free-tier notes (checked Nov 2026)

- **AWS.** New accounts get up to $200 in credits on the Free plan, which ends after 6 months or when the credits run out. This pipeline writes a few MB a month, so S3 cost is close to zero. Set a billing alarm anyway.
- **DuckDB (default).** Free. The daily job rebuilds a DuckDB warehouse from the full S3 history and uploads it as a run artifact. The same dbt project runs on both adapters because the SQL is portable and dialect differences go through `dbt.dateadd` / `dbt.date_trunc`.
- **Snowflake (optional).** Paid after a trial of 30 days or $400 of credits, whichever comes first. If you try it, the XS warehouse with 60 s auto-suspend uses a tiny fraction of that, and the resource monitor is a hard stop.
- **GitHub.** Scheduled workflows in public repos are auto-disabled after 60 days without repository activity. Push a commit or re-enable the workflow.

## Design decisions

- **ELT with an immutable raw layer.** Every file in S3 is exactly what the API returned plus lineage, so history can be replayed or re-modelled without calling the APIs again.
- **Raw columns are text; staging does the typing.** A schema surprise turns into a test failure with a clear message instead of a 3 a.m. load error.
- **Overlapping extraction windows + de-dup in staging.** Ember and EIA revise recent history. Re-pulling the last 5 years / 24 months / 45 days and keeping the newest version per key handles revisions without any upsert logic in Python.
- **One raw-table contract** (`loaders/contracts.py`) generates the DuckDB inserts and the (optional, untested) Snowflake `COPY INTO` SQL from one definition.
- **Business rules live in seeds** (fuel taxonomy, plausible price bounds, why each country matters). Analysts can change them without touching SQL.
- **Least privilege.** API keys and storage credentials live in GitHub Secrets, API keys are scrubbed from request logs (`ingestion/http.py`), and the dashboard needs no credentials at all. `infra/aws/` contains IAM policies that scope an AWS user to the `raw/` prefix for anyone deploying on AWS.

## What I'd add next

- Swap the AWS access keys for GitHub OIDC (`role-to-assume`) so no long-lived AWS secret is stored.
- Incremental dbt models (`is_incremental()`) once history grows past a few million rows.
- Indonesia-specific sources (ESDM / PLN statistics) via a document-extraction step, because Ember has no monthly series for Indonesia.
- A text-to-SQL chat tab in the dashboard, reusing the read-only query layer in `dashboard/queries.py`.
- Singapore wholesale electricity prices (USEP), the market that drives Singapore power-retail margins.

## Repository layout

```
config/pipeline.yml          what to ingest (countries, datasets, series, windows)
ingestion/                   extract: HTTP client, Ember + EIA clients, storage, CLI
loaders/                     load: raw contracts, Snowflake COPY INTO, DuckDB loader
transform/                   dbt project (models, seeds, generic + singular tests)
warehouse/snowflake/         one-time Snowflake setup SQL
infra/aws/                   IAM policies (least privilege)
scripts/                     fixtures, offline runner, chaos injector, dashboard snapshot export
dashboard/                   Streamlit app, query layer, charts, committed CSV snapshot
tests/                       pytest unit tests + synthetic API fixtures
.github/workflows/           ci.yml (every push), pipeline.yml (daily cron), audit.yml (weekly pip-audit)
```
