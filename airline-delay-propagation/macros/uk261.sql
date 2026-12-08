{#
    UK261 (the retained EU261 regulation) fixed compensation per passenger for an arrival delay
    of 3 hours or more, or a cancellation with under 14 days' notice, unless caused by
    extraordinary circumstances. Bands are by great-circle distance.
#}

{% macro uk261_amount_gbp(distance_km_expr) -%}
    case
        when {{ distance_km_expr }} <= 1500 then 220
        when {{ distance_km_expr }} <= 3500 then 350
        else 520
    end
{%- endmacro %}
