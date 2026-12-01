from datetime import date, datetime, timezone

import pyarrow as pa
import pytest

from cycle_hire_table.errors import SchemaError
from cycle_hire_table.expressions import Filter, Predicate, micros_to_day, to_micros
from cycle_hire_table.schema import TRIPS_SCHEMA

STARTED_AT = TRIPS_SCHEMA.by_name("started_at").id


def test_parse_handles_and_quotes_and_case():
    f = Filter.parse("started_at >= 2026-11-03 and member_id = 'M00042' AND fare_gbp<2.5")
    assert [(p.column, p.op, p.value) for p in f.predicates] == [
        ("started_at", ">=", "2026-11-03"),
        ("member_id", "=", "M00042"),
        ("fare_gbp", "<", "2.5"),
    ]
    assert str(Filter.parse("")) == "TRUE"


@pytest.mark.parametrize("text", ["started_at", "started_at ~ 3", "1abc = 2"])
def test_parse_rejects_malformed_predicates(text):
    with pytest.raises(SchemaError):
        Filter.parse(text)


def test_bind_coerces_values_and_rejects_bad_ones():
    bound = Filter.parse("started_at >= 2026-11-03 AND duration_s > 60 AND fare_gbp <= 1.5").bind(
        TRIPS_SCHEMA
    )
    values = [p.value for _f, p in bound.terms]
    assert values == [to_micros(datetime(2026, 11, 3)), 60, 1.5]
    with pytest.raises(SchemaError, match="not a valid long"):
        Filter.parse("duration_s = soon").bind(TRIPS_SCHEMA)
    with pytest.raises(SchemaError, match="unsupported operator"):
        Predicate("duration_s", "LIKE", 1)


def test_timestamp_helpers_are_utc():
    assert to_micros(date(1970, 1, 2)) == 86_400_000_000
    assert to_micros(datetime(1970, 1, 1, 1, tzinfo=timezone.utc)) == 3_600_000_000
    assert micros_to_day(to_micros("2026-11-04T23:59:59")) == "2026-11-04"


@pytest.mark.parametrize(
    ("op", "value", "low", "high", "expected"),
    [
        ("=", 5, 1, 10, True),
        ("=", 11, 1, 10, False),
        ("<", 1, 1, 10, False),
        ("<=", 1, 1, 10, True),
        (">", 10, 1, 10, False),
        (">=", 10, 1, 10, True),
        ("!=", 3, 3, 3, False),
        ("!=", 3, 1, 10, True),
        ("=", 3, None, None, False),
    ],
)
def test_min_max_pruning_is_conservative_but_tight(op, value, low, high, expected):
    assert Predicate("x", op, value).might_match_range(low, high) is expected


def test_partition_pruning_treats_strict_bounds_inclusively():
    lt = Filter.parse("started_at < 2026-11-04T09:00:00").bind(TRIPS_SCHEMA)
    assert lt.might_match_partition(STARTED_AT, "2026-11-04")  # earlier hours of the same day qualify
    assert not lt.might_match_partition(STARTED_AT, "2026-11-05")
    eq = Filter.parse("started_at = 2026-11-04T09:00:00 AND member_id = M1").bind(TRIPS_SCHEMA)
    assert eq.might_match_partition(STARTED_AT, "2026-11-04")
    assert not eq.might_match_partition(STARTED_AT, "2026-11-03")


def test_missing_column_stats_mean_all_null_so_file_is_skipped():
    bound = Filter.parse("duration_s > 1").bind(TRIPS_SCHEMA)
    assert not bound.might_match_stats({})


def test_mask_matches_exactly_and_treats_null_as_false():
    data = pa.table({"member_id": ["M1", None, "M2"], "fare_gbp": [1.0, 2.0, 3.0]})
    schema = TRIPS_SCHEMA
    bound = Filter.parse("member_id != M2").bind(schema)
    assert bound.mask(data).to_pylist() == [True, False, False]
    assert Filter().bind(schema).mask(data) is None
