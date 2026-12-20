{#
  The metric layer. OEE, availability, performance and quality are ratios of sums of seconds.
  Each macro takes a fct_shift_oee-grain relation being grouped, so the ratio is always formed
  after adding up and never by averaging ratios.
#}
{% macro oee() -%}
    sum(good_seconds) / nullif(sum(planned_seconds), 0)
{%- endmacro %}

{% macro availability() -%}
    sum(run_seconds) / nullif(sum(planned_seconds), 0)
{%- endmacro %}

{% macro performance() -%}
    sum(output_seconds) / nullif(sum(run_seconds), 0)
{%- endmacro %}

{% macro quality() -%}
    sum(good_seconds) / nullif(sum(output_seconds), 0)
{%- endmacro %}
