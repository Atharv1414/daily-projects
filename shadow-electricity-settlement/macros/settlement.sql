{# Losses are higher when the wires are busy. The band depends on UK clock time. #}
{% macro loss_band(local_hour) -%}
    case
        when {{ local_hour }} >= 16 and {{ local_hour }} < 19 then 'peak'
        when {{ local_hour }} < 7 then 'night'
        else 'day'
    end
{%- endmacro %}

{# kWh at the meter to MWh at the edge of the grid. This is the volume a supplier pays for. #}
{% macro allocated_mwh(kwh, loss_factor, correction_factor) -%}
    ({{ kwh }} * {{ loss_factor }} * {{ correction_factor }} / 1000.0)
{%- endmacro %}

{# Share of energy settled on real reads. Always a ratio of sums, never an average of shares. #}
{% macro actual_share(kwh, is_actual) -%}
    (sum({{ kwh }}) filter (where {{ is_actual }}) / nullif(sum({{ kwh }}), 0))
{%- endmacro %}
