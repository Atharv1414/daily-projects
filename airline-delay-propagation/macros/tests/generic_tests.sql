{# Fails for every row where the column is negative. #}
{% test non_negative(model, column_name) %}
    select {{ column_name }}
    from {{ model }}
    where {{ column_name }} < 0
{% endtest %}

{# Fails for every row outside [min_value, max_value]; nulls are allowed. #}
{% test within_range(model, column_name, min_value, max_value) %}
    select {{ column_name }}
    from {{ model }}
    where {{ column_name }} < {{ min_value }} or {{ column_name }} > {{ max_value }}
{% endtest %}

{# Fails when the combination of columns is not unique. #}
{% test unique_combination(model, combination) %}
    select
        {{ combination | join(', ') }},
        count(*) as n
    from {{ model }}
    group by {{ combination | join(', ') }}
    having count(*) > 1
{% endtest %}
