"""Load step: raw storage -> warehouse RAW schema.

    python -m loaders --target duckdb       # local / CI / free fallback
    python -m loaders --target snowflake    # prod (S3 external stage)
    python -m loaders --print-sql           # show Snowflake DDL + COPY statements
"""

from __future__ import annotations

import argparse
import logging
import os
import sys

from loaders.contracts import RAW_TABLES


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--target", choices=["duckdb", "snowflake"], default=os.getenv("WAREHOUSE_TARGET", "duckdb"))
    p.add_argument("--duckdb-path", default=os.getenv("DUCKDB_PATH", "data/warehouse.duckdb"))
    p.add_argument("--print-sql", action="store_true")
    args = p.parse_args(argv)
    logging.basicConfig(level="INFO", format="%(asctime)s %(levelname)s %(name)s %(message)s")

    if args.print_sql:
        from loaders.snowflake_loader import copy_into_sql, create_table_sql

        for t in RAW_TABLES.values():
            print(create_table_sql(t) + ";\n\n" + copy_into_sql(t) + ";\n")
        return 0

    if args.target == "snowflake":
        from loaders import snowflake_loader

        stats = snowflake_loader.load()
    else:
        from ingestion.settings import load_settings
        from ingestion.storage import get_storage
        from loaders import duckdb_loader

        con = duckdb_loader.connect(args.duckdb_path)
        try:
            stats = duckdb_loader.load(con, get_storage(load_settings()))
        finally:
            con.close()

    logging.getLogger("loaders").info("load complete target=%s rows=%s", args.target, stats)
    return 0


if __name__ == "__main__":
    sys.exit(main())
