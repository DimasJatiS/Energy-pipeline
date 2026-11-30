{#
  Headline mart. One row per country and year answering:
    - How gas- / coal-dependent is each ASEAN grid, and how fast is that changing?
      (gas-fired generation & LNG demand -> Keppel's power business,
       gas pipelines / offshore facilities -> Timas' EPCIC pipeline)
    - How fast are renewables and carbon intensity moving? (decarbonisation demand)
    - What was the oil & gas price backdrop that year? (upstream capex sentiment)
#}
with fuels as (
    select * from {{ ref('int_generation_yearly_by_fuel') }}
),

totals as (
    select
        country_code,
        year,
        sum(generation_twh)                                                   as total_generation_twh,
        sum(case when fuel_group = 'fossil'     then generation_twh else 0 end) as fossil_twh,
        sum(case when fuel_series = 'Coal'      then generation_twh else 0 end) as coal_twh,
        sum(case when fuel_series = 'Gas'       then generation_twh else 0 end) as gas_twh,
        sum(case when is_renewable              then generation_twh else 0 end) as renewable_twh,
        sum(case when is_variable_renewable     then generation_twh else 0 end) as wind_solar_twh
    from fuels
    group by country_code, year
),

prices as (
    select
        cast(extract(year from price_date) as integer)                as year,
        avg(case when benchmark = 'brent'     then price end)         as brent_avg_usd_per_bbl,
        avg(case when benchmark = 'henry_hub' then price end)         as henry_hub_avg_usd_per_mmbtu,
        count(distinct case when benchmark = 'brent' then price_date end) as brent_trading_days
    from {{ ref('int_spot_prices_daily_enriched') }}
    group by cast(extract(year from price_date) as integer)
)

select
    t.country_code,
    c.country_name,
    c.business_relevance,
    t.year,
    t.total_generation_twh,
    100.0 * (t.total_generation_twh / nullif(prev.total_generation_twh, 0) - 1) as generation_growth_pct,
    100.0 * t.fossil_twh     / nullif(t.total_generation_twh, 0)  as fossil_share_pct,
    100.0 * t.coal_twh       / nullif(t.total_generation_twh, 0)  as coal_share_pct,
    100.0 * t.gas_twh        / nullif(t.total_generation_twh, 0)  as gas_share_pct,
    100.0 * t.renewable_twh  / nullif(t.total_generation_twh, 0)  as renewable_share_pct,
    100.0 * t.wind_solar_twh / nullif(t.total_generation_twh, 0)  as wind_solar_share_pct,
    t.gas_twh                                                     as gas_generation_twh,
    t.gas_twh - prev.gas_twh                                      as gas_generation_change_twh,
    ci.carbon_intensity_gco2_per_kwh,
    p.brent_avg_usd_per_bbl,
    p.henry_hub_avg_usd_per_mmbtu,
    -- partial-year price averages are flagged rather than hidden
    coalesce(p.brent_trading_days, 0) < 240                       as is_price_year_partial
from totals as t
left join totals as prev
    on prev.country_code = t.country_code and prev.year = t.year - 1
left join {{ ref('countries') }} as c
    on c.country_code = t.country_code
left join {{ ref('stg_ember__carbon_intensity_yearly') }} as ci
    on ci.country_code = t.country_code and ci.year = t.year
left join prices as p
    on p.year = t.year
