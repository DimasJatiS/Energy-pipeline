"""Data-quality demo: land deliberately broken records, then watch dbt catch them.

    python scripts/inject_bad_data.py && make load transform   # -> tests FAIL
    make demo                                                  # -> clean rebuild

Injected problems (each newer than the good data, so it wins de-duplication).
Failing staging tests make dbt SKIP every downstream mart, so bad rows never reach them:
  1. Negative generation for Indonesian coal          -> accepted_range (min 0)
  2. Singapore gas share of 140%                       -> accepted_range (0-100)
  3. Brent at 9,999 $/bbl (a units/typo error)         -> accepted_range (-50..300)
  4. A Henry Hub price of "NA"                         -> try_cast -> NULL -> not_null
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
os.environ.setdefault("STORAGE_BACKEND", "local")

from ingestion.settings import load_settings  # noqa: E402
from ingestion.storage import get_storage  # noqa: E402
from ingestion.writer import RunManifest, new_run_id, utc_now_str, write_batch  # noqa: E402

storage = get_storage(load_settings())
m = RunManifest(run_id=new_run_id(), started_at_utc=utc_now_str(), mode="chaos", storage_root=storage.uri_root)


def gen(code: str, name: str, series: str, twh: float, share: float) -> dict:
    return {"entity": name, "entity_code": code, "is_aggregate_entity": False, "date": "2024",
            "series": series, "is_aggregate_series": False,
            "generation_twh": twh, "share_of_generation_pct": share}


write_batch(storage, m, source="ember", dataset="generation_yearly", partition="CHAOS", records=[
    gen("IDN", "Indonesia", "Coal", -12.5, 58.0),
    gen("SGP", "Singapore", "Gas", 58.0, 140.0),
])
base = {"duoarea": "NA", "area-name": "NA", "product": "X", "product-name": "X",
        "process": "X", "process-name": "X", "series-description": "chaos", "units": "$/BBL"}
write_batch(storage, m, source="eia", dataset="spot_prices_daily", partition="CHAOS", records=[
    base | {"period": "2025-11-03", "series": "RBRTE", "value": 9999},
    base | {"period": "2025-11-04", "series": "RNGWHHD", "value": "NA"},
])
print("injected:", *[f["key"] for f in m.files], sep="\n  ")
