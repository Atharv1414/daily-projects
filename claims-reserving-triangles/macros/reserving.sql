{# Quarter number counted from 2021 Q1 = 0, so development periods are simple differences. #}
{% macro quarter_index(d) -%}
    ((year({{ d }}) - 2021) * 4 + quarter({{ d }}) - 1)
{%- endmacro %}

{# Label such as 2023Q4 for a quarter index. #}
{% macro quarter_label(q) -%}
    (cast(2021 + ({{ q }}) // 4 as varchar) || 'Q' || cast(({{ q }}) % 4 + 1 as varchar))
{%- endmacro %}

{# The valuation quarter index, from the valuation_date var. #}
{% macro valuation_quarter() -%}
    {{ quarter_index("cast('" ~ var('valuation_date') ~ "' as date)") }}
{%- endmacro %}

{# Pence to pounds, kept as DECIMAL so totals reconcile to the penny. #}
{% macro gbp(pence) -%}
    cast(({{ pence }}) / 100.0 as decimal(18, 2))
{%- endmacro %}
