{#
  Generic (model-level) test: the given columns together form a unique key,
  i.e. the model's declared grain holds. Returns each duplicated key.

    data_tests:
      - unique_combination_of_columns:
          arguments: {combination_of_columns: [country_code, year, fuel]}
#}
{% test unique_combination_of_columns(model, combination_of_columns) %}
    {%- set cols = combination_of_columns | join(', ') -%}
select {{ cols }}, count(*) as n_rows
from {{ model }}
group by {{ cols }}
having count(*) > 1
{% endtest %}
