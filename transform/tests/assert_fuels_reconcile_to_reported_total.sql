{#
  Reconciliation test: our sum of fuel-level generation must match Ember's own
  "Total generation" aggregate within 1%. This is the classic "do the parts add
  up to the reported whole?" check finance and ops teams expect from a pipeline.
#}
{{ config(severity='error', warn_if='>0', error_if='>2') }}

with fuels as (
    select country_code, year, sum(generation_twh) as fuels_twh
    from {{ ref('int_generation_yearly_by_fuel') }}
    group by country_code, year
),

reported as (
    select country_code, year, generation_twh as reported_twh
    from {{ ref('stg_ember__generation_yearly') }}
    where is_aggregate_series and fuel_series = 'Total generation'
)

select
    r.country_code,
    r.year,
    r.reported_twh,
    f.fuels_twh,
    100.0 * abs(f.fuels_twh - r.reported_twh) / nullif(r.reported_twh, 0) as diff_pct
from reported as r
left join fuels as f
    on f.country_code = r.country_code and f.year = r.year
where f.fuels_twh is null
   or abs(f.fuels_twh - r.reported_twh) > 0.01 * r.reported_twh
