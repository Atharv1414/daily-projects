{# UK wall-clock time to UTC and back. Shifts are set in local time, machines log in UTC. #}
{% macro uk_to_utc(local_timestamp) -%}
    (timezone('Europe/London', {{ local_timestamp }}) at time zone 'UTC')
{%- endmacro %}

{% macro utc_to_uk(utc_timestamp) -%}
    timezone('Europe/London', timezone('UTC', {{ utc_timestamp }}))
{%- endmacro %}

{# When a shift starts and ends. A shift whose end hour is the smaller one ends on the next day. #}
{% macro shift_start_utc(shift_date, pattern) -%}
    {{ uk_to_utc(shift_date ~ ' + to_hours(cast(' ~ pattern ~ '.start_hour as bigint))') }}
{%- endmacro %}

{% macro shift_end_utc(shift_date, pattern) -%}
    {{ uk_to_utc(
        shift_date ~ ' + to_hours(cast(' ~ pattern ~ '.end_hour + if('
        ~ pattern ~ '.end_hour < ' ~ pattern ~ '.start_hour, 24, 0) as bigint))'
    ) }}
{%- endmacro %}
