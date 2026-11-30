# ASEAN Energy Dashboard — UI Layout

Status: draft for review · Date: 2026-11-30
Implements the screens in the [spec](2026-11-30-energy-dashboard-design.md) §6 (F1–F17). Stack: Streamlit 1.67 (`st.columns`, `st.tabs`, `st.metric`, `st.altair_chart`).

Sources for the decisions below: ui-ux-pro-max design system (query "energy analytics dashboard data professional", density 8, variance 3) → *Minimalism & Swiss Style*, slate + status-green palette, dense dashboard spacing; ui-ux-pro-max chart domain → sorted bar for ranking, line for trends (≤ 6 series, never hue alone). The skill's colour-blind palette search returned no relevant match, so the chart palette is hand-picked and contrast-checked (table in §5). The skill's Fira font pairing is **not** adopted: it needs an external font load, and Streamlit's default sans-serif is enough for v1.

Numbers inside the wireframes are illustrative. Real values come from the snapshot.

## 1. Principles

1. **Answer first.** The Overview tab shows the headline numbers with no interaction. Controls never sit above the first KPI row.
2. **One unit per axis, units in every title.** `%`, `TWh`, `gCO₂/kWh`, `USD/bbl`, `USD/MMBtu`.
3. **Never colour alone.** Legends and tooltips on every chart. Lines also differ by dash pattern when more than 3 series. Bars carry value labels.
4. **Honest freshness.** The header always says when the data was refreshed and whether it is live. Partial periods are labelled.
5. **Dense but calm.** Wide layout, 8–32 px spacing, bordered metric cards, no decoration, no emoji icons.

## 2. Page frame (all tabs)

```
┌──────────────┬───────────────────────────────────────────────────────────────────────┐
│ SIDEBAR      │ ⚠ Synthetic test data — not real figures.          (only if not live) │
│              │                                                                       │
│ ASEAN Energy │ ASEAN Energy Dashboard                                         (h1)   │
│ Dashboard    │ Power mix, gas demand and oil & gas prices for six ASEAN markets.     │
│              │ Updated 2026-11-30 23:40 UTC · live data · 65 tests passed  (caption) │
│ Countries    │                                                                       │
│ [IDN][SGP].. │ ┌─────────┬───────────┬──────────────────┬──────────────┐             │
│              │ │Overview │ Power mix │ Oil & gas prices │ Data quality │  (st.tabs)  │
│ Years        │ └─────────┴───────────┴──────────────────┴──────────────┘             │
│ 2015 ━━━ 2025│                                                                       │
│              │   … tab content …                                                     │
│ ───────────  │                                                                       │
│ About        │ ───────────────────────────────────────────────────────────────────── │
│ Repo ↗       │ Data: Ember (CC BY 4.0), U.S. EIA (public domain). Built with Python, │
│ Pipeline ↗   │ dbt, DuckDB/Snowflake, GitHub Actions.                     (caption)  │
└──────────────┴───────────────────────────────────────────────────────────────────────┘
```

- `st.set_page_config(page_title="ASEAN Energy Dashboard", layout="wide")`.
- Sidebar order: title (`st.sidebar.title`), `Countries` multiselect, `Years` range slider, divider, About links (repo, GitHub Actions page) as `st.sidebar.markdown` links.
- Header caption format: `Updated {generated_at_utc:%Y-%m-%d %H:%M} UTC · {source} data · {pass} tests passed`. When `dbt` is null, drop the last part.
- Footer attribution is required by Ember's licence and stays on every tab.

## 3. Tabs

### 3.1 Overview (F5–F7)

```
┌────────────────────┬────────────────────┬────────────────────┬────────────────────┐
│ Singapore gas share│ Indonesia coal     │ Brent (Nov 2026)   │ Henry Hub (Nov 26) │
│ 91.1 %             │ share  69.4 %      │ $63.20             │ $3.41              │
│ ▲ 0.1 pp vs 2024   │ ▲ 1.0 pp vs 2024   │ ▼ $2.10 vs Oct     │ ▲ $0.20 vs Oct     │
└────────────────────┴────────────────────┴────────────────────┴────────────────────┘
┌──────────────────────────────────────────────────────┬─────────────────────────────┐
│ Gas share of generation, 2025 (%)                    │ Why these markets           │
│ Singapore   ███████████████████████████ 91.1         │ ┌─────────────────────────┐ │
│ Thailand    ██████████████████ 61.5                  │ │ Singapore               │ │
│ Malaysia    ██████████ 33.2                          │ │ Keppel home market: …   │ │
│ Philippines █████ 16.4                               │ └─────────────────────────┘ │
│ Indonesia   ███▌ 11.6                                │ ┌─────────────────────────┐ │
│ Viet Nam    ██ 6.0                                   │ │ Indonesia               │ │
│                              Share of generation (%) │ │ Timas home market: …    │ │
└──────────────────────────────────────────────────────┴─────────────────────────────┘
```

- KPI row: `st.columns(4)`, each `st.metric(label, value, delta, border=True)`. Share deltas in percentage points (`"+0.1 pp"`), price deltas in USD (`"-$2.10"`). `delta_color="off"` for shares (a rise is not good or bad), `"normal"` for prices. Missing → value `"—"`, no delta. The label includes the period: `Brent (Nov 2026)` from the latest complete month.
- Lower row: `st.columns([2, 1])`. Left `gas_share_bar`: horizontal bars, sorted descending, value labels at bar end, height `40 px × countries + 60`. Single colour `Gas` blue. Right: one `st.container(border=True)` per selected country with `**country_name**` and the `business_relevance` caption. Singapore and Indonesia first, then alphabetical.
- Countries the sidebar excludes are not drawn. With no country selected, the tab shows only the info message (F4).

### 3.2 Power mix (F8–F12)

```
Country [Indonesia ▾]                                       (st.selectbox, width ~ 1/4)
┌────────────────────────────────────────────────────────────────────────────────────┐
│ Indonesia: generation by fuel (TWh)                                                │
│  ▇▇ stacked columns per year, fuels in seed order: Coal, Gas, Other fossil,        │
│     Nuclear, Hydro, Bioenergy, Other renewables, Solar, Wind                       │
│  legend right · tooltip: year, fuel, TWh, share %                   height 360 px  │
└────────────────────────────────────────────────────────────────────────────────────┘
┌──────────────────────────────────────────┬─────────────────────────────────────────┐
│ Indonesia: share of generation (%)       │ Carbon intensity (gCO₂/kWh)             │
│ 3 lines: Gas (solid), Coal (dashed),     │ one line per selected country,          │
│ Renewables (dotted)       height 300 px  │ dash pattern per country  height 300 px │
└──────────────────────────────────────────┴─────────────────────────────────────────┘
┌────────────────────────────────────────────────────────────────────────────────────┐
│ Gas-fired generation (TWh)  · one line per selected country        height 320 px  │
└────────────────────────────────────────────────────────────────────────────────────┘
▸ Data table (st.expander, collapsed): st.dataframe(profile, hide_index=True)
  [Download CSV]  (st.download_button, file name asean_power_profile_{from}-{to}.csv)
```

- Country select options = sidebar selection in display order (SGP, IDN, then alphabetical). Default Indonesia when selected, else the first option.
- Point markers on lines (`point=True`) so single-year gaps from NULLs stay visible.

### 3.3 Oil & gas prices (F13–F15)

```
┌────────────────────────────────────────────────────────────────────────────────────┐
│ Crude oil: Brent and WTI, monthly average (USD/bbl)                 height 320 px  │
│ Brent solid, WTI dashed · tooltip: month, benchmark, USD/bbl, "month to date" flag │
└────────────────────────────────────────────────────────────────────────────────────┘
┌──────────────────────────────────────────┬─────────────────────────────────────────┐
│ Henry Hub gas, monthly average           │ Brent–WTI spread (USD/bbl)              │
│ (USD/MMBtu)               height 300 px  │ bars, zero baseline       height 300 px │
└──────────────────────────────────────────┴─────────────────────────────────────────┘
st.caption: "Monthly averages of daily EIA spot prices. The current month is month to date."
```

- Date window: `date(year_from, 1, 1)` to `date(year_to, 12, 31)` from the sidebar.
- The current month (`month_start >= first day of generated_at month`) is drawn at 50 % opacity and its tooltip shows `month to date`.

### 3.4 Data quality (F16–F17)

```
✅ Last dbt build passed · 2026-11-30 23:39 UTC        (st.success)   — or —
⛔ Last dbt build had failing tests — marts may be stale.   (st.error)
┌──────────────┬──────────────┬──────────────┬──────────────┐
│ Tests passed │ Warnings     │ Failed       │ Skipped      │  st.metric × 4, border=True
│ 65           │ 0            │ 0            │ 0            │
└──────────────┴──────────────┴──────────────┴──────────────┘
Raw tables                                                   (st.subheader)
┌──────────────────────────────┬──────────┬─────────────────────┐
│ Table                        │ Rows     │ Last loaded (UTC)   │  st.dataframe, hide_index
│ eia_spot_prices_daily        │ 9,019    │ 2026-11-30 23:38    │
└──────────────────────────────┴──────────┴─────────────────────┘
Coverage: years 2010–2025 · prices to Nov 2026 · source: live          (st.caption)
How quality is enforced: 57 dbt tests (grain, ranges, freshness, reconciliation)
and a CI chaos test that must fail on corrupted data. [README ↗]       (st.markdown)
```

- With `dbt` null: `st.warning("No dbt run results were exported with this snapshot.")` replaces the status line and the four metrics. This tab ignores the sidebar filters.

## 4. Empty, error and loading states

| State | Where | Render |
|---|---|---|
| Snapshot missing | whole app | `st.error("Dashboard snapshot not found in {dir}. Run \`make transform snapshot\` first.")` then `st.stop()` |
| Not live data | top of page | `st.warning("Synthetic test data — not real figures.")` |
| No countries selected | Overview, Power mix | `st.info("Select at least one country in the sidebar.")`, no charts |
| Metric NULL | KPI tile | value `—`, no delta |
| Metric NULL | line chart | gap in the line, points on either side |
| Loading | first run | Streamlit's default spinner; data is cached (`st.cache_resource`), later reruns are instant |

## 5. Visual tokens

`.streamlit/config.toml` (Streamlit 1.67 supports `[theme.light]` and `[theme.dark]`; the viewer's light/dark setting picks one):

```toml
[theme]
baseRadius = "0.5rem"
showWidgetBorder = true

[theme.light]
primaryColor = "#1E293B"
backgroundColor = "#FFFFFF"
secondaryBackgroundColor = "#F1F5F9"
textColor = "#0F172A"
borderColor = "#CBD5E1"

[theme.dark]
primaryColor = "#15803D"  # white chip text 5.0:1, 3.6:1 on background
backgroundColor = "#0F172A"
secondaryBackgroundColor = "#1B2336"
textColor = "#F8FAFC"
borderColor = "#475569"
```

Chart colours (`dashboard/charts.py` constants). The ratios are WCAG contrast against `#FFFFFF` / `#0F172A`. All are ≥ 3.0, the non-text minimum, on both themes:

| Key | Hex | Light | Dark |
|---|---|---|---|
| Coal | `#78716C` | 4.8 | 3.7 |
| Gas | `#0072B2` | 5.2 | 3.4 |
| Other fossil | `#8C564B` | 5.9 | 3.0 |
| Nuclear | `#AA4499` | 5.3 | 3.4 |
| Hydro | `#0F8B8D` | 4.1 | 4.3 |
| Bioenergy | `#2E7D32` | 5.1 | 3.5 |
| Other renewables | `#6A8F3A` | 3.7 | 4.8 |
| Solar | `#D97706` | 3.2 | 5.6 |
| Wind | `#8B5CF6` | 4.2 | 4.2 |
| Unmapped fuel | `#64748B` | 4.8 | 3.7 |
| SGP | `#D62728` | 5.0 | 3.6 |
| IDN | `#1F77B4` | 4.8 | 3.7 |
| MYS | `#E07B00` | 3.0 | 6.0 |
| THA | `#17A398` | 3.1 | 5.7 |
| VNM | `#5A9E3A` | 3.3 | 5.4 |
| PHL | `#9467BD` | 4.3 | 4.2 |
| Brent | `#0072B2` | 5.2 | 3.4 |
| WTI | `#D97706` | 3.2 | 5.6 |
| Henry Hub | `#2E7D32` | 5.1 | 3.5 |

Country dash patterns (lines with > 3 series): SGP solid `[1,0]`, IDN `[6,3]`, MYS `[2,2]`, THA `[8,3,2,3]`, VNM `[4,4]`, PHL `[1,3]`.

Chart rules: Altair, `use_container_width=True`, title = chart title from §3, axis titles with units, `labelFontSize 12`, gridlines horizontal only, no chart background (`config.view.stroke=None`, `background="transparent"`) so both themes show through. Bar value labels in the theme's text colour.

## 6. Responsive behaviour

- Streamlit stacks `st.columns` vertically below ~640 px. Order in code = order on mobile, so the KPI row stays first and Gas share comes before the country cards.
- The sidebar collapses to the hamburger on mobile, and the filters keep their defaults. That's why Overview must read correctly with defaults (all countries, 2015–latest).
- Charts use container width. No fixed-pixel widths anywhere.

## 7. Pre-delivery checklist (from ui-ux-pro-max, adapted to Streamlit)

- [ ] No emoji as icons in charts or labels. Status lines may use Streamlit's built-in `st.success`/`st.error` icons.
- [ ] Every chart: title, axis titles with units, legend (multi-series), tooltip.
- [ ] Light and dark theme checked via the Streamlit menu → Settings → Theme.
- [ ] Widths 375, 768, 1440 px: no horizontal scroll, KPI tiles readable.
- [ ] Keyboard: sidebar widgets and tabs reachable with Tab, visible focus (Streamlit default, not overridden).
- [ ] Synthetic banner visible when `source != "live"`.
