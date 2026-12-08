{#
    UK clock rules without a time-zone database: British Summer Time runs from the last Sunday
    in March to the last Sunday in October (switching at 01:00 UTC). Flights run 06:00-22:00,
    so a date-level test is exact for this airline. DuckDB's dayofweek() is 0 for Sunday.
#}

{% macro last_sunday(year_expr, month) -%}
    (make_date({{ year_expr }}, {{ month }}, 31)
        - cast(dayofweek(make_date({{ year_expr }}, {{ month }}, 31)) as integer))
{%- endmacro %}

{% macro is_bst(date_expr) -%}
    ({{ date_expr }} >= {{ last_sunday('year(' ~ date_expr ~ ')', 3) }}
        and {{ date_expr }} < {{ last_sunday('year(' ~ date_expr ~ ')', 10) }})
{%- endmacro %}

{# Local wall-clock minutes after midnight on a date -> UTC timestamp. #}
{% macro local_to_utc(date_expr, local_minutes_expr) -%}
    (cast({{ date_expr }} as timestamp)
        + to_minutes(cast({{ local_minutes_expr }} as bigint)
            - case when {{ is_bst(date_expr) }} then 60 else 0 end))
{%- endmacro %}

{# UTC timestamp -> UK local timestamp. #}
{% macro utc_to_local(ts_expr) -%}
    ({{ ts_expr }} + case when {{ is_bst('cast(' ~ ts_expr ~ ' as date)') }}
        then interval 1 hour else interval 0 hour end)
{%- endmacro %}

{% macro hhmm_to_minutes(text_expr) -%}
    (cast(split_part({{ text_expr }}, ':', 1) as integer) * 60
        + cast(split_part({{ text_expr }}, ':', 2) as integer))
{%- endmacro %}

{% macro minutes_between(start_expr, end_expr) -%}
    (date_diff('second', {{ start_expr }}, {{ end_expr }}) / 60.0)
{%- endmacro %}
