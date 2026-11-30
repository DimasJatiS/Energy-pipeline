import logging

import pytest
import responses
from responses import matchers

from ingestion.http import SourceError, build_session, redact
from ingestion.sources import eia, ember

EMBER = "https://api.ember-energy.org/v1"
EIA = "https://api.eia.gov/v2"


def _gen(code="IDN", series="Coal", date="2024"):
    return {"entity": "Indonesia", "entity_code": code, "is_aggregate_entity": False, "date": date,
            "series": series, "is_aggregate_series": False, "generation_twh": 200.1,
            "share_of_generation_pct": 58.2}


@responses.activate
def test_ember_fetch_returns_records_and_sends_params():
    responses.get(
        f"{EMBER}/electricity-generation/yearly",
        json={"stats": {}, "data": [_gen(), _gen(series="Gas")]},
        match=[matchers.query_param_matcher(
            {"entity_code": "IDN", "start_date": "2020", "api_key": "k"})],
    )
    rows = ember.fetch(build_session(total_retries=0), base_url=EMBER,
                       endpoint="electricity-generation/yearly", entity_code="IDN",
                       start_date="2020", api_key="k")
    assert [r["series"] for r in rows] == ["Coal", "Gas"]


@responses.activate
def test_ember_schema_drift_fails_loudly():
    bad = _gen()
    del bad["generation_twh"]
    responses.get(f"{EMBER}/electricity-generation/yearly", json={"data": [bad]})
    with pytest.raises(SourceError, match="schema drift"):
        ember.fetch(build_session(total_retries=0), base_url=EMBER,
                    endpoint="electricity-generation/yearly", entity_code="IDN",
                    start_date="2020", api_key="k")


@responses.activate
def test_retries_on_429_then_succeeds():
    url = f"{EMBER}/carbon-intensity/yearly"
    responses.get(url, status=429)
    responses.get(url, json={"data": [{"entity": "Singapore", "entity_code": "SGP", "date": "2024",
                                       "emissions_intensity_gco2_per_kwh": 410.0}]})
    rows = ember.fetch(build_session(total_retries=2, backoff_factor=0), base_url=EMBER,
                       endpoint="carbon-intensity/yearly", entity_code="SGP",
                       start_date="2020", api_key="k")
    assert len(rows) == 1 and len(responses.calls) == 2


@responses.activate
def test_http_error_never_leaks_api_key(caplog):
    responses.get(f"{EMBER}/electricity-generation/yearly", status=401, body="bad key")
    caplog.set_level(logging.DEBUG)
    with pytest.raises(SourceError) as exc:
        ember.fetch(build_session(total_retries=0), base_url=EMBER,
                    endpoint="electricity-generation/yearly", entity_code="IDN",
                    start_date="2020", api_key="SUPER-SECRET")
    assert "SUPER-SECRET" not in str(exc.value)
    assert "SUPER-SECRET" not in caplog.text


def test_redact():
    assert redact("https://x/y?api_key=abc&x=1") == "https://x/y?api_key=***&x=1"


@responses.activate
def test_eia_paginates_until_total():
    url = f"{EIA}/petroleum/pri/spt/data/"
    rows = [{"period": f"2025-01-{d:02d}", "series": "RBRTE", "value": 70 + d} for d in range(1, 6)]
    for offset in (0, 2, 4):
        responses.get(url, json={"response": {"total": "5", "data": rows[offset:offset + 2]}},
                      match=[matchers.query_param_matcher({"offset": str(offset)}, strict_match=False)])
    out = eia.fetch(build_session(total_retries=0), base_url=EIA, route="petroleum/pri/spt",
                    series="RBRTE", start="2025-01-01", api_key="k", page_size=2)
    assert [r["period"] for r in out] == [r["period"] for r in rows]
    assert len(responses.calls) == 3


@responses.activate
def test_eia_rejects_unexpected_shape():
    responses.get(f"{EIA}/petroleum/pri/spt/data/", json={"error": "invalid api_key"})
    with pytest.raises(SourceError, match="response.data"):
        eia.fetch(build_session(total_retries=0), base_url=EIA, route="petroleum/pri/spt",
                  series="RBRTE", start="2025-01-01", api_key="k")
