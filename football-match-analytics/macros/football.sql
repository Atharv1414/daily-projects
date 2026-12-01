{#
  Shot geometry on a 105 x 68 m pitch. Event coordinates are 0-100 in both axes, measured in
  the attacking direction of the team on the ball, so the goal centre is (100, 50).
#}
{% macro shot_distance_m(x, y) -%}
    sqrt(power((100.0 - {{ x }}) * 1.05, 2) + power(({{ y }} - 50.0) * 0.68, 2))
{%- endmacro %}

{# Angle (radians) subtended by the 7.32 m goal mouth from the shot location. #}
{% macro shot_angle_rad(x, y) -%}
    atan2(
        7.32 * (100.0 - {{ x }}) * 1.05,
        power((100.0 - {{ x }}) * 1.05, 2) + power(({{ y }} - 50.0) * 0.68, 2) - power(3.66, 2)
    )
{%- endmacro %}

{#
  Expected-goals model: logistic regression on distance, angle, header and pressure.
  Penalties use a fixed conversion rate. Coefficients are documented in docs/ARCHITECTURE.md.
#}
{% macro xg(x, y, is_header, under_pressure, is_penalty) -%}
    case
        when {{ is_penalty }} then 0.76
        else 1.0 / (1.0 + exp(-(
            -0.55
            - 0.12 * {{ shot_distance_m(x, y) }}
            + 1.20 * {{ shot_angle_rad(x, y) }}
            - 0.90 * cast({{ is_header }} as integer)
            - 0.35 * cast({{ under_pressure }} as integer)
        )))
    end
{%- endmacro %}

{% macro match_points(goals_for, goals_against) -%}
    case
        when {{ goals_for }} > {{ goals_against }} then {{ var('win_points') }}
        when {{ goals_for }} = {{ goals_against }} then 1
        else 0
    end
{%- endmacro %}

{% macro result_code(goals_for, goals_against) -%}
    case
        when {{ goals_for }} > {{ goals_against }} then 'W'
        when {{ goals_for }} = {{ goals_against }} then 'D'
        else 'L'
    end
{%- endmacro %}
