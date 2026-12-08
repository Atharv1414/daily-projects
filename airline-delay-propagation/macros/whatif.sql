{#
    Minutes by which sector n's schedule moves in the turnaround what-if, given the replay row p
    of the previous sector (which carries the strategy and buffer).
#}
{% macro shift(p, n) -%}
    (case {{ p }}.strategy
        when 'every turn' then {{ p }}.buffer_min * ({{ n }}.sector_seq - 1)
        else {{ p }}.buffer_min * least({{ n }}.sector_seq - 1, 1)
    end)
{%- endmacro %}
