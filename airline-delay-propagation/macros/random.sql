{#
    Deterministic pseudo-random numbers for the data generator. DuckDB's hash() is stable for a
    given DuckDB version, so the same project builds the same data every time and on every
    machine. Pass a key that is unique per draw plus a salt naming what is being drawn.
#}

{% macro unit_random(key, salt) -%}
    ((hash(cast({{ key }} as varchar) || '|{{ salt }}') % 1000003) / 1000003.0)
{%- endmacro %}

{# Exponential draw with the given mean (minutes), from an inverse CDF. #}
{% macro exp_random(key, salt, mean) -%}
    (-ln(1.0 - {{ unit_random(key, salt) }}) * ({{ mean }}))
{%- endmacro %}

{# Approximately normal draw: sum of four uniforms, centred and scaled (Irwin-Hall). #}
{% macro normal_random(key, salt, mean, sd) -%}
    (({{ mean }}) + ({{ sd }}) * sqrt(3.0) * (
        {{ unit_random(key, salt ~ '_n1') }} + {{ unit_random(key, salt ~ '_n2') }}
        + {{ unit_random(key, salt ~ '_n3') }} + {{ unit_random(key, salt ~ '_n4') }} - 2.0
    ))
{%- endmacro %}
