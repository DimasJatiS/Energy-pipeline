-- Grain: one row per country, year and fuel.
with fuels as (
    select * from {{ ref('int_generation_yearly_by_fuel') }}
)

select
    cur.country_code,
    cur.year,
    cur.fuel_series,
    cur.fuel_group,
    cur.is_renewable,
    cur.generation_twh,
    cur.share_of_generation_pct,
    prev.generation_twh                                         as generation_twh_prev_year,
    cur.generation_twh - prev.generation_twh                    as yoy_change_twh,
    100.0 * (cur.generation_twh - prev.generation_twh)
        / nullif(prev.generation_twh, 0)                        as yoy_change_pct
from fuels as cur
left join fuels as prev
    on  prev.country_code = cur.country_code
    and prev.fuel_series  = cur.fuel_series
    and prev.year         = cur.year - 1
