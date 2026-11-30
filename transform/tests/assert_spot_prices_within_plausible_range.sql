{#
  Per-benchmark range check driven by seeds/price_benchmarks.csv, so the rule
  lives in data, not code: WTI may go negative (it did on 2020-04-20), Brent
  and Henry Hub may not, and nothing should exceed a sane ceiling.
#}
select
    price_date,
    benchmark,
    price,
    min_plausible,
    max_plausible
from {{ ref('int_spot_prices_daily_enriched') }}
where price < min_plausible
   or price > max_plausible
