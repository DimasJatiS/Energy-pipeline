with latest as (
    {{ latest_record(source('eia', 'eia_spot_prices_daily'), ['series', 'period']) }}
)

select
    series                          as series_id,
    cast(period as date)            as price_date,
    -- try_cast: a non-numeric value (e.g. "NA") becomes NULL and is caught by
    -- the not_null test instead of crashing the load
    try_cast(value as double)       as price,
    units                           as source_unit,
    series_description,
    cast(_ingested_at_utc as timestamp) as ingested_at_utc,
    _run_id                         as run_id
from latest
