with latest as (
    {{ latest_record(source('ember', 'ember_carbon_intensity_yearly'), ['entity_code', 'period']) }}
)

select
    upper(entity_code)                                   as country_code,
    cast(substr(period, 1, 4) as integer)                as year,
    try_cast(emissions_intensity_gco2_per_kwh as double) as carbon_intensity_gco2_per_kwh,
    cast(_ingested_at_utc as timestamp)                  as ingested_at_utc,
    _run_id                                              as run_id
from latest
where coalesce(cast(is_aggregate_entity as boolean), false) = false
