-- Grain: one row per benchmark and trading day.
select
    price_date,
    series_id,
    benchmark,
    commodity,
    unit,
    price,
    avg(price) over (
        partition by series_id order by price_date
        rows between 19 preceding and current row
    )                                                       as price_20d_moving_avg,
    100.0 * (price - lag(price) over (partition by series_id order by price_date))
        / nullif(abs(lag(price) over (partition by series_id order by price_date)), 0)
                                                            as daily_change_pct
from {{ ref('int_spot_prices_daily_enriched') }}
