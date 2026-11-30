# ASEAN Energy Dashboard Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A public Streamlit dashboard over the pipeline's marts, refreshed daily by the existing GitHub Actions pipeline, at $0.

**Architecture:** After `dbt build` on DuckDB, `scripts/export_snapshot.py` writes the marts the dashboard needs to `dashboard/snapshot/*.csv` + `meta.json`, and the pipeline commits them. The Streamlit app reads only that snapshot through `dashboard/queries.py` (DuckDB in-memory views over the CSVs, bound parameters) and draws Altair charts from `dashboard/charts.py`.

**Tech Stack:** Python 3.12, Streamlit ≥1.40 (resolves to 1.67), Altair + pandas (bundled with Streamlit), DuckDB, pytest + `streamlit.testing.v1.AppTest`.

**Spec:** `docs/superpowers/specs/2026-11-30-energy-dashboard-design.md` (PRD, requirements F1–F17, snapshot contract, ERD). Contract: `docs/superpowers/specs/2026-11-30-energy-dashboard-openapi.yaml`. Visual layout: `docs/superpowers/specs/2026-11-30-energy-dashboard-layout.md`.

## Global Constraints

- App dependencies: only `streamlit>=1.40,<2` and `duckdb>=1.1,<2`, in `dashboard/requirements.txt`. No Plotly, no extra packages.
- `requires-python >=3.11`; CI and Streamlit Community Cloud use Python 3.12. Ruff `line-length = 130`, rules `E,F,I,B,UP` must pass.
- Every SQL statement that takes a caller value uses bound parameters (`?` / `$name`). File paths from configuration are the only values formatted into SQL.
- Never put two units on one axis. Every chart has a title, and every axis title includes its unit (`%`, `TWh`, `gCO₂/kWh`, `USD/bbl`, `USD/MMBtu`).
- Exact UI copy:
  - synthetic banner: `Synthetic test data — not real figures.`
  - empty selection: `Select at least one country in the sidebar.`
  - failing dbt: `Last dbt build had failing tests — marts may be stale.`
  - missing snapshot: `Dashboard snapshot not found in {dir}. Run \`make transform snapshot\` first.`
- `make snapshot` defaults to `--source synthetic`; only the pipeline (and the author, on purpose) passes `--source live`.
- Do not use `make clean`/`make demo` in instructions for real data: they delete `data/`.

## Review Focus

1. A metric that is NULL for one country/year (e.g. carbon intensity missing). Expected: KPI tile shows `—`, line chart has a gap, no exception. Pinned in Task 2 (`test_latest_profile_keeps_null_metrics`) and Task 3 (fixture contains the NULL; `test_app_renders_live_snapshot`).
2. The current calendar month is in the price data with only a few trading days. Expected: KPI tiles use the latest complete month, not the partial one. Pinned in Task 2 (`test_price_kpis_skip_partial_month`).
3. A fuel series in the facts that is missing from the `fuel_types` seed. Expected: still drawn, sorted last (`display_order = 99`). Pinned in Task 2 (`test_fuel_mix_orders_by_seed_and_keeps_unknown_fuel`).
4. A snapshot exported after a failing dbt build. Expected: red status line on Data quality, rest of app still renders. Pinned in Task 3 (`test_app_flags_failing_dbt`).
5. The demo's synthetic snapshot gets committed and deployed by mistake. Expected: warning banner at top of every page. Pinned in Task 3 (`test_app_warns_on_synthetic`).

---

### Task 1: Snapshot export

**Files:**
- Create: `scripts/export_snapshot.py`
- Create: `tests/test_export_snapshot.py`
- Modify: `tests/conftest.py` (add `tiny_warehouse` and `tiny_snapshot` fixtures)
- Modify: `Makefile` (add `snapshot` target and `SNAPSHOT_SOURCE ?= synthetic`; add `snapshot` to `.PHONY`)

**Interfaces:**
- Produces: `export_snapshot(duckdb_path: Path, out_dir: Path, source: str, run_results_path: Path | None, now_utc: datetime) -> dict` — writes the five CSVs + `meta.json` (spec §8 table and shape), returns the meta dict. Raises `ValueError` if `source not in {"live", "synthetic"}`.
- Produces: `main(argv: list[str] | None = None) -> int` — CLI flags `--source {live,synthetic}` (default `synthetic`), `--duckdb-path` (default env `DUCKDB_PATH` or `data/warehouse.duckdb`), `--out` (default `dashboard/snapshot`), `--run-results` (default `transform/target/run_results.json`; missing file → `dbt: null`).
- Produces: `SNAPSHOT_TABLES: dict[str, tuple[str, str]]` — file stem → (`schema.table`, `order by` clause), exactly the five rows of spec §8.
- Produces fixtures (`tests/conftest.py`): `tiny_warehouse(tmp_path) -> Path` (DuckDB file) and `tiny_snapshot(tiny_warehouse, tmp_path) -> Path` (snapshot dir exported with `source="live"`, `now_utc=datetime(2024, 12, 10, tzinfo=UTC)`, and a `run_results.json` with statuses `[pass, success, warn]`).

`tiny_warehouse` contents (columns exactly as the ERD; unspecified numeric columns may be any non-null value):

| table | rows |
|---|---|
| `reference.countries` | IDN Indonesia "Timas home market", SGP Singapore "Keppel home market" |
| `reference.fuel_types` | Coal fossil 1, Gas fossil 2, Solar clean 8 |
| `marts.mart_country_power_profile_yearly` | SGP 2023 gas 91.0; SGP 2024 gas 91.1 coal 0.9; IDN 2023 coal 68.4 gas 12.0; IDN 2024 coal 69.4 gas 11.6 **carbon_intensity NULL** |
| `marts.fct_generation_yearly` | IDN 2024: Coal 366.6, Gas 61.3, Solar 3.2, `Mystery fuel` 0.5 (fuel_group `unmapped`) |
| `marts.mart_energy_prices_monthly` | 2024-10-01 brent 75.0 hh 2.20 days 21; 2024-11-01 brent 72.0 hh 2.50 days 20; 2024-12-01 brent 70.0 hh 3.10 days 5 |
| `raw._load_log` | `ember_generation_yearly` 2 files 100+50 rows; `eia_spot_prices_daily` 1 file 30 rows |

- [ ] **Step 1: Write the failing tests** in `tests/test_export_snapshot.py`

```python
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
    assert {t["table"]: t["rows"] for t in meta["raw_tables"]} == {"ember_generation_yearly": 150, "eia_spot_prices_daily": 30}

def test_missing_run_results_gives_null_dbt(tiny_warehouse, tmp_path): ...   # run_results_path=tmp_path/"nope.json" -> meta["dbt"] is None
def test_rejects_unknown_source(tiny_warehouse, tmp_path): ...             # source="prod" -> pytest.raises(ValueError)
def test_export_is_deterministic(tiny_warehouse, tmp_path): ...            # two exports -> identical bytes for every CSV
```

- [ ] **Step 2: Run to verify failure** — `pytest tests/test_export_snapshot.py -v` → FAIL (`ModuleNotFoundError: scripts.export_snapshot` or fixture missing).

- [ ] **Step 3: Implement `scripts/export_snapshot.py`** — open the warehouse `read_only=True`; for each `SNAPSHOT_TABLES` entry `COPY (select * from {table} order by {key}) TO '{out}/{stem}.csv' (HEADER, DELIMITER ',')`; build meta from `run_results.json` statuses (spec §8 counting rule), `raw._load_log` (`sum(row_count)`, `max(loaded_at_utc)` per `table_name`, sorted by table), and coverage from the profile and prices tables. Write `meta.json` with `indent=2, sort_keys=True`. Import the module in tests as `from scripts.export_snapshot import export_snapshot` (root is already on `sys.path` in `conftest.py`; add an empty `scripts/__init__.py` if needed).

- [ ] **Step 4: Add the Makefile target**

```make
SNAPSHOT_SOURCE ?= synthetic
snapshot:           ## export marts for the dashboard (SNAPSHOT_SOURCE=live for real data)
	$(PY) scripts/export_snapshot.py --source $(SNAPSHOT_SOURCE)
```

- [ ] **Step 5: Verify** — `pytest tests/test_export_snapshot.py -v` → 5 PASS; `ruff check .` → clean. Then on the real warehouse (do not run `make demo`): `make snapshot SNAPSHOT_SOURCE=live` → `dashboard/snapshot/` holds 6 files, total < 1 MB (`du -sh dashboard/snapshot`).

- [ ] **Step 6: Commit**

```bash
git add scripts/export_snapshot.py tests/test_export_snapshot.py tests/conftest.py Makefile dashboard/snapshot
git commit -m "feat(dashboard): export marts snapshot for the dashboard"
```

---

### Task 2: Query layer and KPI helpers

**Files:**
- Create: `dashboard/requirements.txt` (`streamlit>=1.40,<2`, `duckdb>=1.1,<2`)
- Create: `dashboard/queries.py`, `dashboard/kpis.py`
- Create: `tests/test_dashboard_queries.py`
- Modify: `requirements-dev.txt` (add `-r dashboard/requirements.txt`)
- Modify: `pyproject.toml` `[tool.pytest.ini_options]` → `pythonpath = [".", "dashboard"]`

**Interfaces:**
- Consumes: `tiny_snapshot` fixture (Task 1).
- Produces (`queries.py`, names = OpenAPI `operationId`s):
  - `REQUIRED_FILES: tuple[str, ...]` — the five CSV names + `meta.json`.
  - `connect(snapshot_dir: Path) -> duckdb.DuckDBPyConnection` — in-memory DB with one view per CSV, view name = file stem. Raises `FileNotFoundError` naming every missing file.
  - `get_meta(snapshot_dir: Path) -> dict`
  - `list_countries(con) -> pd.DataFrame`
  - `get_power_profile(con, countries: Sequence[str], year_from: int, year_to: int) -> pd.DataFrame`
  - `get_latest_profile(con, countries: Sequence[str]) -> pd.DataFrame`
  - `get_fuel_mix(con, country: str, year_from: int, year_to: int) -> pd.DataFrame` — columns `year, fuel_series, fuel_group, generation_twh, share_of_generation_pct, display_order` (left join `fuel_types`, `coalesce(display_order, 99)`), sorted `year, display_order, fuel_series`.
  - `get_prices_monthly(con, date_from: date, date_to: date) -> pd.DataFrame`
  - Range functions raise `ValueError` when from > to.
- Produces (`kpis.py`, pure pandas):
  - `profile_kpi(profile: pd.DataFrame, country: str, column: str) -> tuple[float | None, float | None]` — (value at the country's max year, value minus previous year); `None` for NaN/missing.
  - `price_kpis(prices: pd.DataFrame, generated_at_utc: str) -> dict[str, tuple[float | None, float | None]]` — keys `"brent"`, `"henry_hub"`; uses the latest `month_start` before the first day of `generated_at_utc`'s month, delta vs the month before it.

- [ ] **Step 1: Write the failing tests** in `tests/test_dashboard_queries.py` (`import queries, kpis`)

```python
def test_connect_reports_missing_files(tiny_snapshot):
    (tiny_snapshot / "mart_energy_prices_monthly.csv").unlink()
    with pytest.raises(FileNotFoundError, match="mart_energy_prices_monthly.csv"):
        queries.connect(tiny_snapshot)

def test_power_profile_filters(con):
    df = queries.get_power_profile(con, ["IDN"], 2023, 2024)
    assert df["country_code"].tolist() == ["IDN", "IDN"] and df["year"].tolist() == [2023, 2024]

def test_power_profile_empty_and_hostile_input(con):
    assert queries.get_power_profile(con, [], 2023, 2024).empty
    assert queries.get_power_profile(con, ["IDN'); drop view countries; --"], 2023, 2024).empty
    assert len(queries.list_countries(con)) == 2

def test_ranges_must_be_ordered(con):
    with pytest.raises(ValueError):
        queries.get_power_profile(con, ["IDN"], 2024, 2023)
    with pytest.raises(ValueError):
        queries.get_prices_monthly(con, date(2024, 12, 1), date(2024, 1, 1))

def test_latest_profile_keeps_null_metrics(con):
    df = queries.get_latest_profile(con, ["IDN", "SGP"])
    assert df["year"].tolist() == [2024, 2024]
    assert pd.isna(df.loc[df.country_code == "IDN", "carbon_intensity_gco2_per_kwh"]).all()

def test_fuel_mix_orders_by_seed_and_keeps_unknown_fuel(con):
    df = queries.get_fuel_mix(con, "IDN", 2024, 2024)
    assert df["fuel_series"].tolist() == ["Coal", "Gas", "Solar", "Mystery fuel"]
    assert df["display_order"].tolist()[-1] == 99

def test_prices_window(con):
    assert len(queries.get_prices_monthly(con, date(2024, 11, 1), date(2024, 12, 31))) == 2

def test_profile_kpi(con):
    assert kpis.profile_kpi(queries.get_power_profile(con, ["SGP"], 2023, 2024), "SGP", "gas_share_pct") == pytest.approx((91.1, 0.1))
    assert kpis.profile_kpi(queries.get_power_profile(con, ["IDN"], 2023, 2024), "IDN", "carbon_intensity_gco2_per_kwh")[0] is None

def test_price_kpis_skip_partial_month(con):
    prices = queries.get_prices_monthly(con, date(2024, 1, 1), date(2024, 12, 31))
    k = kpis.price_kpis(prices, "2024-12-10T00:00:00Z")
    assert k["brent"] == pytest.approx((72.0, -3.0)) and k["henry_hub"] == pytest.approx((2.50, 0.30))
```
(`con` fixture: `queries.connect(tiny_snapshot)`, defined in this test file.)

- [ ] **Step 2: Run to verify failure** — `pytest tests/test_dashboard_queries.py -v` → FAIL (`ModuleNotFoundError: queries`).

- [ ] **Step 3: Implement `dashboard/queries.py` and `dashboard/kpis.py`** — views via `read_csv('{path}', header=true)` (auto-detect gives INTEGER year, DATE month_start, BOOLEAN flags; assert this in a test if detection surprises you). Country filter: `list_contains($countries::varchar[], country_code)`. Results via `.df()`.

- [ ] **Step 4: Verify** — `uv pip install --only-binary cryptography -r requirements-dev.txt`, then `pytest -q` → all tests pass (existing 14 + Task 1 + Task 2); `ruff check .` clean.

- [ ] **Step 5: Commit**

```bash
git add dashboard/requirements.txt dashboard/queries.py dashboard/kpis.py tests/test_dashboard_queries.py requirements-dev.txt pyproject.toml
git commit -m "feat(dashboard): read-only query layer and KPI helpers"
```

---

### Task 3: Charts and Streamlit app

**Files:**
- Create: `dashboard/charts.py`, `dashboard/app.py`, `.streamlit/config.toml`
- Create: `tests/test_dashboard_app.py`
- Modify: `Makefile` (add `dashboard:` → `streamlit run dashboard/app.py`, add to `.PHONY`)
- Modify: `.gitignore` (add `.streamlit/secrets.toml`)

**Interfaces:**
- Consumes: everything Task 2 produces; `SNAPSHOT_DIR = Path(os.getenv("DASHBOARD_SNAPSHOT_DIR", Path(__file__).parent / "snapshot"))`.
- Produces (`charts.py`, each returns `alt.Chart` / `alt.LayerChart`, colours and sizes from the layout doc):
  - `gas_share_bar(latest: pd.DataFrame) -> alt.Chart` (F6)
  - `fuel_mix_stacked(mix: pd.DataFrame) -> alt.Chart` (F8; colour domain = `fuel_series` sorted by `display_order`)
  - `share_lines(profile: pd.DataFrame) -> alt.Chart` (F9; melt `gas_share_pct, coal_share_pct, renewable_share_pct`)
  - `country_lines(profile: pd.DataFrame, column: str, title: str, unit: str) -> alt.Chart` (F10, F11)
  - `price_lines(prices: pd.DataFrame, columns: dict[str, str], title: str, unit: str) -> alt.Chart` (F14; `columns` maps column → legend label)
  - `spread_bars(prices: pd.DataFrame) -> alt.Chart` (F15)
- App structure (spec §6): `st.set_page_config(page_title="ASEAN Energy Dashboard", layout="wide")`; sidebar filters F1; banner F2; snapshot-missing guard F3 (`st.error` + `st.stop()`); `st.tabs(["Overview", "Power mix", "Oil & gas prices", "Data quality"])` with F4–F17. Connection via `@st.cache_resource def get_con(path: str)`. KPI tiles via `st.metric`, `None` → `"—"`, values formatted `f"{v:.1f} %"` for shares and `f"${v:.2f}"` for prices.

- [ ] **Step 1: Write the failing tests** in `tests/test_dashboard_app.py`

```python
def run_app(snapshot_dir, monkeypatch):
    monkeypatch.setenv("DASHBOARD_SNAPSHOT_DIR", str(snapshot_dir))
    return AppTest.from_file("dashboard/app.py", default_timeout=60).run()

def test_app_renders_live_snapshot(tiny_snapshot, monkeypatch):
    at = run_app(tiny_snapshot, monkeypatch)
    assert not at.exception
    assert [t.label for t in at.tabs] == ["Overview", "Power mix", "Oil & gas prices", "Data quality"]
    assert any(m.label == "Singapore gas share" and m.value == "91.1 %" for m in at.metric)
    assert not at.warning

def test_app_warns_on_synthetic(...)        # export with source="synthetic" -> "Synthetic test data — not real figures." in at.warning[0].value
def test_app_missing_snapshot(tmp_path, monkeypatch)   # empty dir -> "make transform snapshot" in at.error[0].value, not at.exception
def test_app_empty_selection(...)           # at.sidebar.multiselect[0].set_value([]).run() -> "Select at least one country in the sidebar." in [i.value for i in at.info]
def test_app_flags_failing_dbt(...)         # run_results with a "fail" status -> "Last dbt build had failing tests — marts may be stale." in [e.value for e in at.error]
```

- [ ] **Step 2: Run to verify failure** — `pytest tests/test_dashboard_app.py -v` → FAIL (app file missing).

- [ ] **Step 3: Implement `charts.py`, `app.py`, `.streamlit/config.toml`** following the layout doc (theme colours, section order, chart heights). Tooltips on every chart; the current month's tooltip in `spread_bars`/`price_lines` says `month to date`.

- [ ] **Step 4: Verify** — `pytest -q` → all pass; `ruff check .` clean; `make dashboard` → open http://localhost:8501 with the live snapshot from Task 1, click through all four tabs, toggle light/dark in the Streamlit menu, no exceptions in the terminal.

- [ ] **Step 5: Commit**

```bash
git add dashboard/charts.py dashboard/app.py .streamlit/config.toml tests/test_dashboard_app.py Makefile .gitignore
git commit -m "feat(dashboard): Streamlit app with overview, power mix, prices and data quality"
```

---

### Task 4: Daily refresh, CI smoke test, docs

**Files:**
- Modify: `.github/workflows/pipeline.yml`
- Modify: `.github/workflows/ci.yml`
- Modify: `README.md` (new `## Dashboard` section after `## Findings`; "What I'd add next" drops the dashboard bullet)

**Interfaces:**
- Consumes: `scripts/export_snapshot.py` CLI (Task 1), `dashboard/app.py` (Task 3).

- [ ] **Step 1: pipeline.yml** — `permissions: contents: write` (keep `issues: write`). After "Source freshness", add:

```yaml
      - name: Export dashboard snapshot
        if: env.WAREHOUSE_TARGET == 'duckdb'
        run: python scripts/export_snapshot.py --source live

      - name: Commit dashboard snapshot
        if: env.WAREHOUSE_TARGET == 'duckdb' && github.ref == 'refs/heads/main'
        run: |
          git config user.name "github-actions[bot]"
          git config user.email "41898282+github-actions[bot]@users.noreply.github.com"
          git add dashboard/snapshot
          git diff --cached --quiet && exit 0
          git commit -m "chore(snapshot): refresh dashboard data [skip ci]"
          git pull --rebase && git push
```

- [ ] **Step 2: ci.yml** — between "dbt build on DuckDB" and the chaos step, add a step that runs the app against the demo warehouse (real dbt schemas, not hand-made fixtures):

```yaml
      - name: Dashboard smoke test on demo marts
        run: |
          python scripts/export_snapshot.py --out "$RUNNER_TEMP/snapshot"
          DASHBOARD_SNAPSHOT_DIR="$RUNNER_TEMP/snapshot" python -c "from streamlit.testing.v1 import AppTest; at = AppTest.from_file('dashboard/app.py', default_timeout=60).run(); assert not at.exception, at.exception"
```

- [ ] **Step 3: Verify locally** — `python -c "import yaml; [yaml.safe_load(open(f)) for f in ['.github/workflows/pipeline.yml', '.github/workflows/ci.yml']]"` → no error; run the Step 2 commands against a demo warehouse built in a scratch copy (never `make demo` in the real `data/`) → exit 0.

- [ ] **Step 4: README `## Dashboard`** — what it shows (four tabs, one line each), run locally (`make snapshot SNAPSHOT_SOURCE=live && make dashboard`), deploy once on Streamlit Community Cloud (New app → repo `DimasJatiS/Energy-pipeline`, branch `main`, main file `dashboard/app.py`, Python 3.12), how it refreshes (pipeline commits `dashboard/snapshot/` daily, DuckDB target only; during the Snowflake trial the snapshot keeps the last DuckDB run).

- [ ] **Step 5: Commit**

```bash
git add .github/workflows/pipeline.yml .github/workflows/ci.yml README.md
git commit -m "feat(dashboard): daily snapshot refresh, CI smoke test, docs"
```
