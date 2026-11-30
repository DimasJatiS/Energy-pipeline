"""U.S. EIA Open Data API v2 (https://api.eia.gov/v2).

Daily spot prices for crude oil (Brent, WTI) and natural gas (Henry Hub).
Auth: free API key passed as the `api_key` query parameter.
Responses are paginated with `offset` / `length` (max 5000 rows per page).
"""

from __future__ import annotations

import logging
from typing import Any

import requests

from ingestion.http import SourceError, get_json

log = logging.getLogger(__name__)

REQUIRED_FIELDS = {"period", "series", "value"}
MAX_PAGES = 200  # hard stop so a pagination bug can never loop forever


def fetch(
    session: requests.Session,
    *,
    base_url: str,
    route: str,
    series: str,
    start: str,
    api_key: str,
    end: str | None = None,
    page_size: int = 5000,
    timeout: int = 30,
) -> list[dict[str, Any]]:
    url = f"{base_url.rstrip('/')}/{route.strip('/')}/data/"
    records: list[dict[str, Any]] = []
    offset = 0

    for _ in range(MAX_PAGES):
        params: dict[str, Any] = {
            "api_key": api_key,
            "frequency": "daily",
            "data[0]": "value",
            "facets[series][]": series,
            "start": start,
            "sort[0][column]": "period",
            "sort[0][direction]": "asc",
            "offset": offset,
            "length": page_size,
        }
        if end:
            params["end"] = end

        payload = get_json(session, url, params, timeout)
        response = payload.get("response") if isinstance(payload, dict) else None
        if not isinstance(response, dict) or not isinstance(response.get("data"), list):
            raise SourceError(f"eia {route}/{series}: response has no 'response.data' list")

        page = response["data"]
        for i, rec in enumerate(page):
            missing = REQUIRED_FIELDS - rec.keys()
            if missing:
                raise SourceError(f"eia {series} schema drift: row {offset + i} missing {sorted(missing)}")
        records.extend(page)

        total = int(response.get("total") or 0)  # EIA returns total as a string
        offset += len(page)
        if not page or offset >= total:
            break
    else:
        raise SourceError(f"eia {series}: exceeded {MAX_PAGES} pages, aborting")

    log.info("eia route=%s series=%s start=%s rows=%d", route, series, start, len(records))
    return records
