-- Grain: one row per country, month and fuel (monthly-reporting countries only).
with fuels as (
    select
        g.country_code,
        g.month_start,
        g.fuel_series,
        coalesce(f.fuel_group, 'unmapped') as fuel_group,
        g.generation_twh,
        g.share_of_generation_pct
    from {{ ref('stg_ember__generation_monthly') }} as g
    left join {{ ref('fuel_types') }} as f
        on g.fuel_series = f.fuel_series
    where not g.is_aggregate_series
)

select
    cur.country_code,
    cur.month_start,
    cur.fuel_series,
    cur.fuel_group,
    cur.generation_twh,
    cur.share_of_generation_pct,
    ly.generation_twh                                   as generation_twh_same_month_last_year,
    100.0 * (cur.generation_twh - ly.generation_twh)
        / nullif(ly.generation_twh, 0)                  as yoy_change_pct
from fuels as cur
left join fuels as ly
    on  ly.country_code = cur.country_code
    and ly.fuel_series  = cur.fuel_series
    and ly.month_start  = {{ dbt.dateadd('year', -1, 'cur.month_start') }}
