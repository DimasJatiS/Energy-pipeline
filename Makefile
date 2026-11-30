PY ?= python
WAREHOUSE_TARGET ?= duckdb
DBT_TARGET ?= dev
SNAPSHOT_SOURCE ?= synthetic
# abspath: loader runs from the root, dbt from transform/, so a relative path would split them
export DUCKDB_PATH := $(abspath $(or $(DUCKDB_PATH),data/warehouse.duckdb))
export DBT_PROFILES_DIR ?= $(CURDIR)/transform

.PHONY: install fixtures demo ingest backfill load transform freshness snapshot dashboard test lint chaos docs clean

install:            ## dev dependencies
	$(PY) -m pip install -r requirements-dev.txt

fixtures:           ## regenerate synthetic API fixtures
	$(PY) scripts/make_fixtures.py

demo: clean         ## full pipeline offline: fixtures -> raw -> DuckDB -> dbt (no keys needed)
	$(PY) scripts/run_offline.py --runs 2
	$(MAKE) load transform

ingest:             ## live incremental extract (needs EMBER_API_KEY, EIA_API_KEY)
	$(PY) -m ingestion.cli

backfill:           ## live full-history extract
	$(PY) -m ingestion.cli --mode backfill

load:
	$(PY) -m loaders --target $(WAREHOUSE_TARGET)

transform:          ## seeds + models + all data tests
	cd transform && dbt build --target $(DBT_TARGET)

freshness:
	cd transform && dbt source freshness --target $(DBT_TARGET)

snapshot:           ## export marts for the dashboard (SNAPSHOT_SOURCE=live for real data)
	$(PY) scripts/export_snapshot.py --source $(SNAPSHOT_SOURCE)

dashboard:          ## Streamlit dashboard at http://localhost:8501 (reads dashboard/snapshot/)
	streamlit run dashboard/app.py

lint:
	ruff check .

test: lint          ## lint + unit tests
	$(PY) -m pytest -q

chaos:              ## inject broken records and watch dbt block them
	$(PY) scripts/inject_bad_data.py
	$(MAKE) load
	-$(MAKE) transform

docs:               ## dbt docs site with lineage graph at http://localhost:8080
	cd transform && dbt docs generate --target $(DBT_TARGET) && dbt docs serve --port 8080

clean:
	rm -rf data transform/target transform/logs
