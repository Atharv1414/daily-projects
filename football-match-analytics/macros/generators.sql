{#
  Deterministic pseudo-random numbers for the synthetic league. hash() of the arguments gives a
  repeatable value with no seed state, so every `dbt build` produces identical data.
#}
{% macro uniform(args) -%}
    (cast(hash({{ args }}) % 1000003 as double) / 1000003.0)
{%- endmacro %}

{# Returns an integer in [0, n). #}
{% macro rand_int(args, n) -%}
    cast(hash({{ args }}) % {{ n }} as integer)
{%- endmacro %}
