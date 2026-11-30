{#
  Business-rule test: for each country-year, fuel shares must add up to ~100%.
  A miss usually means a fuel series was dropped or double-counted upstream.
  Warn on any miss; fail the build if more than 2 country-years are off.
#}
{{ config(severity='error', warn_if='>0', error_if='>2') }}

select
    country_code,
    year,
    sum(share_of_generation_pct) as total_share_pct
from {{ ref('int_generation_yearly_by_fuel') }}
group by country_code, year
having abs(sum(share_of_generation_pct) - 100) > {{ var('share_sum_tolerance_pct') }}
