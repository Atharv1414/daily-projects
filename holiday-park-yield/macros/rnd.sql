{#
    A deterministic pseudo-random draw for the generated raw layer.

    DuckDB's hash() of several arguments combines them in a way that leaves the low bits of
    hash(n, 'one') and hash(n, 'two') correlated: two "independent" coin flips salted that way
    came out perfectly anti-correlated, which silently put every booking of one season at one end
    of the arrival range. Hashing the salted value again breaks that, and costs nothing.
#}
{% macro rnd(seed, stream) -%}
    hash(hash({{ seed }}, '{{ stream }}'))
{%- endmacro %}
