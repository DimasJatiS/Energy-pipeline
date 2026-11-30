"""KPI tile values: (value, delta) pairs. None means 'show —'."""

from __future__ import annotations

from datetime import date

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


def current_month(generated_at_utc: str) -> pd.Timestamp:
    """First day of the month the snapshot was made in (that month is still running)."""
    return pd.Timestamp(generated_at_utc).tz_localize(None).to_period("M").to_timestamp()


def _complete(prices: pd.DataFrame, generated_at_utc: str) -> pd.DataFrame:
    return prices[pd.to_datetime(prices["month_start"]) < current_month(generated_at_utc)].sort_values("month_start")


def latest_complete_month(prices: pd.DataFrame, generated_at_utc: str) -> pd.Timestamp | None:
    complete = _complete(prices, generated_at_utc)
    return None if complete.empty else pd.Timestamp(complete.iloc[-1]["month_start"])


def price_kpis(prices: pd.DataFrame, generated_at_utc: str) -> dict[str, tuple[float | None, float | None]]:
    complete = _complete(prices, generated_at_utc)
    out: dict[str, tuple[float | None, float | None]] = {}
    for key, col in PRICE_COLUMNS.items():
        if complete.empty:
            out[key] = (None, None)
            continue
        value = _num(complete.iloc[-1][col])
        prev = _num(complete.iloc[-2][col]) if len(complete) > 1 else None
        out[key] = (value, value - prev if value is not None and prev is not None else None)
    return out


def price_window(year_from: int, year_to: int, year_max: int, price_month_max: str | None) -> tuple[date, date]:
    """Prices run ahead of Ember's yearly data: at the slider's max, show prices up to the latest month."""
    end = date(year_to, 12, 31)
    if year_to == year_max and price_month_max:
        end = max(end, (pd.Timestamp(price_month_max) + pd.offsets.MonthEnd(0)).date())
    return date(year_from, 1, 1), end


def snapshot_age_days(generated_at_utc: str, now: pd.Timestamp) -> float:
    return (pd.Timestamp(now) - pd.Timestamp(generated_at_utc)) / pd.Timedelta(days=1)
