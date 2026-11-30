select
    p.price_date,
    p.series_id,
    b.benchmark,
    b.commodity,
    b.unit,
    p.price,
    b.min_plausible,
    b.max_plausible
from {{ ref('stg_eia__spot_prices_daily') }} as p
inner join {{ ref('price_benchmarks') }} as b
    on p.series_id = b.series_id
