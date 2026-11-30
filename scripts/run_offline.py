"""Run the REAL ingestion code end-to-end with HTTP served from tests/fixtures.

No API keys, no AWS, no internet needed. Used by CI and `make demo`.
The fake server honours entity_code, facets[series][], offset and length,
so filtering and pagination are exercised exactly as against the live APIs.

    python scripts/run_offline.py [--runs 2]
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
from pathlib import Path
from urllib.parse import parse_qs, urlparse

import responses

ROOT = Path(__file__).resolve().parent.parent
FIX = ROOT / "tests" / "fixtures"
sys.path.insert(0, str(ROOT))

EMBER_FILES = {
    "electricity-generation/yearly": "ember_generation_yearly.json",
    "electricity-generation/monthly": "ember_generation_monthly.json",
    "carbon-intensity/yearly": "ember_carbon_intensity_yearly.json",
}


def _load(name: str) -> dict:
    return json.loads((FIX / name).read_text())


def ember_callback(request):
    url = urlparse(request.url)
    endpoint = url.path.split("/v1/", 1)[1]
    q = parse_qs(url.query)
    payload = _load(EMBER_FILES[endpoint])
    code = q.get("entity_code", [None])[0]
    payload["data"] = [r for r in payload["data"] if code is None or r["entity_code"] == code]
    return 200, {"Content-Type": "application/json"}, json.dumps(payload)


def eia_callback(request):
    q = parse_qs(urlparse(request.url).query)
    series = q["facets[series][]"][0]
    offset, length = int(q.get("offset", ["0"])[0]), int(q.get("length", ["5000"])[0])
    rows = [r for r in _load("eia_spot_prices.json")["response"]["data"] if r["series"] == series]
    rows.sort(key=lambda r: r["period"])
    body = {"response": {"total": str(len(rows)), "data": rows[offset: offset + length]}}
    return 200, {"Content-Type": "application/json"}, json.dumps(body)


def main() -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--runs", type=int, default=2,
                   help="run ingestion N times to prove downstream de-duplication")
    args = p.parse_args()

    os.environ.setdefault("STORAGE_BACKEND", "local")
    os.environ.setdefault("EMBER_API_KEY", "offline-demo")
    os.environ.setdefault("EIA_API_KEY", "offline-demo")

    from ingestion import cli

    code = 0
    for _ in range(args.runs):
        with responses.RequestsMock(assert_all_requests_are_fired=False) as mock:
            mock.add_callback(responses.GET, re.compile(r"https://api\.ember-energy\.org/v1/.*"),
                              callback=ember_callback)
            mock.add_callback(responses.GET, re.compile(r"https://api\.eia\.gov/v2/.*"),
                              callback=eia_callback)
            # backfill so the fixed-date fixtures fall inside the extraction window
            code |= cli.main(["--mode", "backfill"])
    if os.environ["STORAGE_BACKEND"] == "local":
        from ingestion.settings import load_settings
        # lets scripts/export_snapshot.py refuse to label this data "live"
        (load_settings().local_data_dir / ".synthetic").write_text("synthetic fixture data from scripts/run_offline.py\n")
    return code


if __name__ == "__main__":
    sys.exit(main())
