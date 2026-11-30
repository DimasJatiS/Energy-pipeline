"""Altair chart builders. Colours and dash patterns come from
docs/superpowers/specs/2026-11-30-energy-dashboard-layout.md §5 (contrast-checked
for light and dark themes). Every chart: title, unit in the axis title, tooltip."""

from __future__ import annotations

import altair as alt
import pandas as pd

FUEL_COLORS = {
    "Coal": "#78716C", "Gas": "#0072B2", "Other fossil": "#8C564B", "Nuclear": "#AA4499", "Hydro": "#0F8B8D",
    "Bioenergy": "#2E7D32", "Other renewables": "#6A8F3A", "Solar": "#D97706", "Wind": "#8B5CF6",
}
UNMAPPED_COLOR = "#64748B"
COUNTRY_COLORS = {"SGP": "#D62728", "IDN": "#1F77B4", "MYS": "#E07B00", "THA": "#17A398", "VNM": "#5A9E3A", "PHL": "#9467BD"}
COUNTRY_DASH = {"SGP": [1, 0], "IDN": [6, 3], "MYS": [2, 2], "THA": [8, 3, 2, 3], "VNM": [4, 4], "PHL": [1, 3]}
SHARE_SERIES = {  # column -> (label, colour, dash)
    "gas_share_pct": ("Gas", "#0072B2", [1, 0]),
    "coal_share_pct": ("Coal", "#78716C", [6, 3]),
    "renewable_share_pct": ("Renewables", "#2E7D32", [2, 2]),
}
PRICE_STYLE = {"Brent": ("#0072B2", [1, 0]), "WTI": ("#D97706", [6, 3]), "Henry Hub": ("#2E7D32", [1, 0])}
MONTH_TO_DATE = "month to date"


def _finish(chart, title: str, height: int):
    return (
        chart.properties(title=title, height=height, background="transparent")
        .configure_view(stroke=None)
        .configure_axis(labelFontSize=12, titleFontSize=12)
        .configure_axisX(grid=False)
        .configure_legend(symbolType="stroke", symbolStrokeWidth=2, labelFontSize=12)
    )


def _country_scale(df: pd.DataFrame) -> tuple[alt.Scale, alt.Scale]:
    pairs = df[["country_code", "country_name"]].drop_duplicates().sort_values("country_code")
    names, codes = pairs["country_name"].tolist(), pairs["country_code"].tolist()
    return (alt.Scale(domain=names, range=[COUNTRY_COLORS.get(c, UNMAPPED_COLOR) for c in codes]),
            alt.Scale(domain=names, range=[COUNTRY_DASH.get(c, [1, 0]) for c in codes]))


def gas_share_bar(latest: pd.DataFrame) -> alt.Chart:
    years = sorted(latest["year"].unique())
    period = str(years[0]) if len(years) == 1 else "latest year"
    data = latest.assign(label=[f"{n} · {v:.1f} %" for n, v in zip(latest["country_name"], latest["gas_share_pct"], strict=True)])
    # Values live in the axis labels: axis text follows the theme, a text mark stays black in dark mode.
    chart = alt.Chart(data).mark_bar(color=FUEL_COLORS["Gas"]).encode(
        y=alt.Y("label:N", sort="-x", title=None),
        x=alt.X("gas_share_pct:Q", title="Share of generation (%)", scale=alt.Scale(domain=[0, 100]),
                axis=alt.Axis(values=[0, 25, 50, 75, 100])),
        tooltip=[alt.Tooltip("country_name:N", title="Country"), alt.Tooltip("year:O", title="Year"),
                 alt.Tooltip("gas_share_pct:Q", title="Gas share (%)", format=".1f")],
    )
    return _finish(chart, f"Gas share of generation, {period} (%)", 40 * len(latest) + 60)


def fuel_mix_stacked(mix: pd.DataFrame, title: str) -> alt.Chart:
    order = mix.sort_values(["display_order", "fuel_series"])["fuel_series"].drop_duplicates().tolist()
    chart = alt.Chart(mix).mark_bar(stroke="white", strokeWidth=0.5).encode(
        x=alt.X("year:O", title="Year", axis=alt.Axis(labelAngle=0)),
        y=alt.Y("sum(generation_twh):Q", title="Generation (TWh)"),
        color=alt.Color("fuel_series:N", title="Fuel", sort=order, legend=alt.Legend(symbolType="square"),
                        scale=alt.Scale(domain=order, range=[FUEL_COLORS.get(f, UNMAPPED_COLOR) for f in order])),
        order=alt.Order("display_order:Q"),
        tooltip=[alt.Tooltip("year:O", title="Year"), alt.Tooltip("fuel_series:N", title="Fuel"),
                 alt.Tooltip("generation_twh:Q", title="TWh", format=".1f"),
                 alt.Tooltip("share_of_generation_pct:Q", title="Share (%)", format=".1f")],
    )
    return _finish(chart, title, 360)


def share_lines(profile: pd.DataFrame, title: str) -> alt.Chart:
    long = profile.melt(id_vars=["year"], value_vars=list(SHARE_SERIES), var_name="col", value_name="share")
    long["series"] = long["col"].map(lambda c: SHARE_SERIES[c][0])
    labels = [v[0] for v in SHARE_SERIES.values()]
    dashes = [v[2] for v in SHARE_SERIES.values()]
    chart = alt.Chart(long).mark_line(point=True).encode(
        x=alt.X("year:O", title="Year", axis=alt.Axis(labelAngle=0)),
        y=alt.Y("share:Q", title="Share of generation (%)"),
        color=alt.Color("series:N", title=None, scale=alt.Scale(domain=labels, range=[v[1] for v in SHARE_SERIES.values()])),
        strokeDash=alt.StrokeDash("series:N", title=None, scale=alt.Scale(domain=labels, range=dashes)),
        tooltip=[alt.Tooltip("year:O", title="Year"), alt.Tooltip("series:N", title="Series"),
                 alt.Tooltip("share:Q", title="Share (%)", format=".1f")],
    )
    return _finish(chart, title, 300)


def country_lines(profile: pd.DataFrame, column: str, title: str, unit: str) -> alt.Chart:
    color, dash = _country_scale(profile)
    chart = alt.Chart(profile).mark_line(point=True).encode(
        x=alt.X("year:O", title="Year", axis=alt.Axis(labelAngle=0)),
        y=alt.Y(f"{column}:Q", title=unit),
        color=alt.Color("country_name:N", title="Country", scale=color),
        strokeDash=alt.StrokeDash("country_name:N", title="Country", scale=dash),
        tooltip=[alt.Tooltip("country_name:N", title="Country"), alt.Tooltip("year:O", title="Year"),
                 alt.Tooltip(f"{column}:Q", title=unit, format=",.1f")],
    )
    return _finish(chart, title, 320)


def _with_period(prices: pd.DataFrame, current_month: pd.Timestamp) -> pd.DataFrame:
    out = prices.copy()
    out["period"] = ["month to date" if pd.Timestamp(m) >= current_month else "complete" for m in out["month_start"]]
    return out


def price_lines(prices: pd.DataFrame, columns: dict[str, str], title: str, unit: str, current_month: pd.Timestamp) -> alt.Chart:
    long = _with_period(prices, current_month).melt(id_vars=["month_start", "period"], value_vars=list(columns),
                                                    var_name="col", value_name="price")
    long["benchmark"] = long["col"].map(columns)
    labels = list(columns.values())
    dashes = [PRICE_STYLE[b][1] for b in labels]
    enc = dict(
        x=alt.X("month_start:T", title="Month"),
        y=alt.Y("price:Q", title=unit),
        color=alt.Color("benchmark:N", title=None, scale=alt.Scale(domain=labels, range=[PRICE_STYLE[b][0] for b in labels])),
        tooltip=[alt.Tooltip("month_start:T", title="Month", format="%b %Y"), alt.Tooltip("benchmark:N", title="Benchmark"),
                 alt.Tooltip("price:Q", title=unit, format=".2f"), alt.Tooltip("period:N", title="Period")],
    )
    line = alt.Chart(long).mark_line().encode(
        strokeDash=alt.StrokeDash("benchmark:N", title=None, scale=alt.Scale(domain=labels, range=dashes)),
        **enc)
    points = alt.Chart(long).mark_point(filled=True, size=18).encode(
        opacity=alt.condition(alt.datum.period == MONTH_TO_DATE, alt.value(0.5), alt.value(1.0)), **enc)
    return _finish(alt.layer(line, points), title, 320)


def spread_bars(prices: pd.DataFrame, current_month: pd.Timestamp) -> alt.Chart:
    chart = alt.Chart(_with_period(prices, current_month)).mark_bar(color=PRICE_STYLE["Brent"][0]).encode(
        x=alt.X("month_start:T", title="Month"),
        y=alt.Y("brent_wti_spread_usd_per_bbl:Q", title="Spread (USD/bbl)"),
        opacity=alt.condition(alt.datum.period == MONTH_TO_DATE, alt.value(0.5), alt.value(1.0)),
        tooltip=[alt.Tooltip("month_start:T", title="Month", format="%b %Y"),
                 alt.Tooltip("brent_wti_spread_usd_per_bbl:Q", title="Brent–WTI (USD/bbl)", format=".2f"),
                 alt.Tooltip("period:N", title="Period")],
    )
    return _finish(chart, "Brent–WTI spread (USD/bbl)", 300)
