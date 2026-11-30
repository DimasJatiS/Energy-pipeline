-- Grain: one row per calendar month. Benchmarks pivoted side by side.
with daily as (
    select
        cast({{ dbt.date_trunc('month', 'price_date') }} as date) as month_start,
        benchmark,
        price_date,
        price
    from {{ ref('int_spot_prices_daily_enriched') }}
)

select
    month_start,
    avg(case when benchmark = 'brent'     then price end)    as brent_avg_usd_per_bbl,
    avg(case when benchmark = 'wti'       then price end)    as wti_avg_usd_per_bbl,
    avg(case when benchmark = 'henry_hub' then price end)    as henry_hub_avg_usd_per_mmbtu,
    avg(case when benchmark = 'brent' then price end)
      - avg(case when benchmark = 'wti' then price end)      as brent_wti_spread_usd_per_bbl,
    min(case when benchmark = 'brent' then price end)        as brent_min_usd_per_bbl,
    max(case when benchmark = 'brent' then price end)        as brent_max_usd_per_bbl,
    count(distinct case when benchmark = 'brent' then price_date end) as brent_trading_days
from daily
group by month_start
