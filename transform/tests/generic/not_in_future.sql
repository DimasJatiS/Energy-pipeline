{#
  Generic test: a date column never points to the future (catches unit /
  parsing mistakes such as swapped day-month or a year parsed as 20250).
#}
{% test not_in_future(model, column_name) %}
select *
from {{ model }}
where {{ column_name }} > current_date
{% endtest %}
