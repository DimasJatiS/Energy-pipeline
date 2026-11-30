{#
  Raw tables are append-only, so the same business key can arrive many times
  (overlapping extraction windows, re-runs, upstream revisions). Keep only the
  most recently ingested version of each key. Portable across DuckDB and Snowflake.
#}
{% macro latest_record(relation, key_columns) -%}
select *
from (
    select
        src.*,
        row_number() over (
            partition by {{ key_columns | join(', ') }}
            order by _ingested_at_utc desc, _run_id desc
        ) as _version_rank
    from {{ relation }} as src
) as versions
where _version_rank = 1
{%- endmacro %}
