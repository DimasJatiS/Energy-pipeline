"""KPI tile values: (value, delta) pairs. None means 'show —'."""

from __future__ import annotations

import pandas as pd

PRICE_COLUMNS = {"brent": "brent_avg_usd_per_bbl", "henry_hub": "henry_hub_avg_usd_per_mmbtu"}


def _num(v) -> float | None:
    return None if v is None or pd.isna(v) else float(v)


def profile_kpi(profile: pd.DataFrame, country: str, column: str) -> tuple[float | None, float | None]:
    rows = profile[profile["country_code"] == country].sort_values("year")
    if rows.empty:
        return None, None
    last = rows.iloc[-1]
    value = _num(last[column])
    prev = rows[rows["year"] == last["year"] - 1]
    prev_value = _num(prev.iloc[0][column]) if not prev.empty else None
    delta = value - prev_value if value is not None and prev_value is not None else None
    return value, delta


def price_kpis(prices: pd.DataFrame, generated_at_utc: str) -> dict[str, tuple[float | None, float | None]]:
    # The month the snapshot was made in is still running: use the last complete month.
    current_month = pd.Timestamp(generated_at_utc).tz_localize(None).to_period("M").to_timestamp()
    complete = prices[pd.to_datetime(prices["month_start"]) < current_month].sort_values("month_start")
    out: dict[str, tuple[float | None, float | None]] = {}
    for key, col in PRICE_COLUMNS.items():
        if complete.empty:
            out[key] = (None, None)
            continue
        value = _num(complete.iloc[-1][col])
        prev = _num(complete.iloc[-2][col]) if len(complete) > 1 else None
        out[key] = (value, value - prev if value is not None and prev is not None else None)
    return out
