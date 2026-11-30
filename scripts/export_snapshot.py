"""Export the marts the dashboard reads into dashboard/snapshot/ (CSV + meta.json).

CSV, not Parquet: the pipeline commits this folder daily and git delta-compresses
text, so the repo stays small. Rows are sorted so unchanged data gives identical bytes.

    python scripts/export_snapshot.py --source live      # real data (pipeline)
    python scripts/export_snapshot.py                    # defaults to synthetic
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from datetime import UTC, datetime
from pathlib import Path

import duckdb

ROOT = Path(__file__).resolve().parent.parent

# file stem -> (table, order by)
SNAPSHOT_TABLES: dict[str, tuple[str, str]] = {
    "mart_country_power_profile_yearly": ("marts.mart_country_power_profile_yearly", "country_code, year"),
    "fct_generation_yearly": ("marts.fct_generation_yearly", "country_code, year, fuel_series"),
    "mart_energy_prices_monthly": ("marts.mart_energy_prices_monthly", "month_start"),
    "countries": ("reference.countries", "country_code"),
    "fuel_types": ("reference.fuel_types", "display_order"),
}
SOURCES = {"live", "synthetic"}


def dbt_summary(run_results_path: Path | None) -> dict | None:
    if run_results_path is None or not run_results_path.exists():
        return None
    rr = json.loads(run_results_path.read_text())
    statuses = [r["status"] for r in rr["results"]]
    return {
        "generated_at": rr["metadata"]["generated_at"],
        "pass": sum(s in ("pass", "success") for s in statuses),
        "warn": statuses.count("warn"),
        "error": sum(s in ("error", "fail") for s in statuses),
        "skipped": statuses.count("skipped"),
    }


SYNTHETIC_MARKER = ".synthetic"  # written into the raw dir by scripts/run_offline.py


def export_snapshot(duckdb_path: Path, out_dir: Path, source: str, run_results_path: Path | None, now_utc: datetime,
                    raw_dir: Path | None = None) -> dict:
    if source not in SOURCES:
        raise ValueError(f"source must be one of {sorted(SOURCES)}, got {source!r}")
    if source == "live" and raw_dir is not None and (raw_dir / SYNTHETIC_MARKER).exists():
        raise ValueError(f"{raw_dir} holds synthetic demo data ({SYNTHETIC_MARKER} marker); refusing to label it live. "
                         "Run `make clean`, then a real backfill, or export with --source synthetic.")
    out_dir.mkdir(parents=True, exist_ok=True)
    con = duckdb.connect(str(duckdb_path), read_only=True)
    try:
        for stem, (table, order_by) in SNAPSHOT_TABLES.items():
            target = str(out_dir / f"{stem}.csv").replace("'", "''")
            con.execute(f"copy (select * from {table} order by {order_by}) to '{target}' (header, delimiter ',')")
        raw_tables = [
            {"table": t, "rows": int(n), "loaded_at_utc": ts.strftime("%Y-%m-%dT%H:%M:%S")}
            for t, n, ts in con.execute(
                "select table_name, sum(row_count), max(loaded_at_utc) from raw._load_log group by 1 order by 1"
            ).fetchall()
        ]
        year_min, year_max = con.execute("select min(year), max(year) from marts.mart_country_power_profile_yearly").fetchone()
        (price_month_max,) = con.execute("select max(month_start) from marts.mart_energy_prices_monthly").fetchone()
    finally:
        con.close()

    meta = {
        "generated_at_utc": now_utc.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "source": source,
        "dbt": dbt_summary(run_results_path),
        "raw_tables": raw_tables,
        "coverage": {
            "year_min": year_min,
            "year_max": year_max,
            "price_month_max": price_month_max.isoformat() if price_month_max else None,
        },
    }
    (out_dir / "meta.json").write_text(json.dumps(meta, indent=2, sort_keys=True) + "\n")
    return meta


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--source", choices=sorted(SOURCES), default="synthetic")
    p.add_argument("--duckdb-path", type=Path, default=Path(os.getenv("DUCKDB_PATH", ROOT / "data" / "warehouse.duckdb")))
    p.add_argument("--out", type=Path, default=ROOT / "dashboard" / "snapshot")
    p.add_argument("--run-results", type=Path, default=ROOT / "transform" / "target" / "run_results.json")
    p.add_argument("--raw-dir", type=Path, default=Path(os.getenv("LOCAL_DATA_DIR", ROOT / "data" / "raw")))
    args = p.parse_args(argv)
    meta = export_snapshot(args.duckdb_path, args.out, args.source, args.run_results, datetime.now(UTC), raw_dir=args.raw_dir)
    print(f"snapshot written to {args.out} (source={meta['source']}, years {meta['coverage']['year_min']}-"
          f"{meta['coverage']['year_max']}, dbt={meta['dbt']})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
