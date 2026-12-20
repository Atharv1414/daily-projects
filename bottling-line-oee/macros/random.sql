{# A repeatable number in [0, 1) from any list of expressions. hash() keeps no state, so every run agrees. #}
{% macro rnd() -%}
    (hash({{ varargs | join(', ') }}) % 1000003 / 1000003.0)
{%- endmacro %}

{# An approximately normal value with mean 0 and standard deviation 1: twelve uniforms less six. #}
{% macro rnd_normal() -%}
    (
        {%- for i in range(12) %}
        {{ rnd(*(varargs + (i | string,))) }}{{ ' +' if not loop.last }}
        {%- endfor %}
        - 6.0
    )
{%- endmacro %}
