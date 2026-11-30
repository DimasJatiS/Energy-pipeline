with latest as (
    {{ latest_record(source('ember', 'ember_generation_yearly'), ['entity_code', 'period', 'series']) }}
)

select
    upper(entity_code)                          as country_code,
    entity                                      as country_name,
    cast(substr(period, 1, 4) as integer)       as year,
    series                                      as fuel_series,
    cast(is_aggregate_series as boolean)        as is_aggregate_series,
    try_cast(generation_twh as double)          as generation_twh,
    try_cast(share_of_generation_pct as double) as share_of_generation_pct,
    cast(_ingested_at_utc as timestamp)         as ingested_at_utc,
    _run_id                                     as run_id
from latest
where coalesce(cast(is_aggregate_entity as boolean), false) = false
