with latest as (
    {{ latest_record(source('ember', 'ember_generation_monthly'), ['entity_code', 'period', 'series']) }}
)

select
    upper(entity_code)                              as country_code,
    entity                                          as country_name,
    -- Ember returns YYYY-MM or YYYY-MM-DD; normalise to the first day of the month
    cast(substr(period, 1, 7) || '-01' as date)     as month_start,
    series                                          as fuel_series,
    cast(is_aggregate_series as boolean)            as is_aggregate_series,
    try_cast(generation_twh as double)              as generation_twh,
    try_cast(share_of_generation_pct as double)     as share_of_generation_pct,
    cast(_ingested_at_utc as timestamp)             as ingested_at_utc,
    _run_id                                         as run_id
from latest
where coalesce(cast(is_aggregate_entity as boolean), false) = false
