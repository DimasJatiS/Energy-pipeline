-- Fuel-level rows only (Ember's aggregate series such as "Fossil" or
-- "Total generation" are excluded and recomputed from fuels downstream).
select
    g.country_code,
    g.year,
    g.fuel_series,
    coalesce(f.fuel_group, 'unmapped')          as fuel_group,
    coalesce(f.is_renewable, false)             as is_renewable,
    coalesce(f.is_variable_renewable, false)    as is_variable_renewable,
    g.generation_twh,
    g.share_of_generation_pct
from {{ ref('stg_ember__generation_yearly') }} as g
left join {{ ref('fuel_types') }} as f
    on g.fuel_series = f.fuel_series
where not g.is_aggregate_series
