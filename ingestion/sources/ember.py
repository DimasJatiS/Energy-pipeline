"""Ember electricity data API (https://api.ember-energy.org/v1).

Generation by fuel and carbon intensity for each country, yearly and monthly.
Auth: free API key passed as the `api_key` query parameter.
"""

from __future__ import annotations

import logging
from typing import Any

import requests

from ingestion.http import SourceError, get_json

log = logging.getLogger(__name__)

# Minimal contract per endpoint family. If Ember renames a field we fail loudly
# at ingestion instead of silently loading NULLs downstream.
REQUIRED_FIELDS = {
    "electricity-generation": {"entity", "entity_code", "date", "series", "generation_twh"},
    "carbon-intensity": {"entity", "entity_code", "date", "emissions_intensity_gco2_per_kwh"},
}


def _family(endpoint: str) -> str:
    return endpoint.split("/")[0]


def fetch(
    session: requests.Session,
    *,
    base_url: str,
    endpoint: str,
    entity_code: str,
    start_date: str,
    api_key: str,
    timeout: int = 30,
    end_date: str | None = None,
) -> list[dict[str, Any]]:
    params: dict[str, Any] = {
        "entity_code": entity_code,
        "start_date": start_date,
        "api_key": api_key,
    }
    if end_date:
        params["end_date"] = end_date

    payload = get_json(session, f"{base_url.rstrip('/')}/{endpoint}", params, timeout)

    if not isinstance(payload, dict) or not isinstance(payload.get("data"), list):
        raise SourceError(f"ember {endpoint}: response has no 'data' list")

    records: list[dict[str, Any]] = payload["data"]
    required = REQUIRED_FIELDS.get(_family(endpoint), set())
    for i, rec in enumerate(records):
        missing = required - rec.keys()
        if missing:
            raise SourceError(
                f"ember {endpoint} schema drift: record {i} missing {sorted(missing)}"
            )

    log.info("ember endpoint=%s entity=%s start=%s rows=%d",
             endpoint, entity_code, start_date, len(records))
    return records
