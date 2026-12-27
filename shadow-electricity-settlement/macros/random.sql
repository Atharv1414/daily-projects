{# A repeatable number in [0, 1) from any list of expressions. hash() keeps no state, so every run agrees. #}
{% macro rnd() -%}
    (hash({{ varargs | join(', ') }}) % 1000003 / 1000003.0)
{%- endmacro %}
