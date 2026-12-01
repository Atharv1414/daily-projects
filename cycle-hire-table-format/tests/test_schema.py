import pyarrow as pa
import pytest

from cycle_hire_table.errors import SchemaError
from cycle_hire_table.schema import TRIPS_SCHEMA, Field, Schema


def _replace(data: pa.Table, name: str, column) -> pa.Table:
    return data.set_column(data.column_names.index(name), name, column)


def test_conform_casts_types_and_fills_missing_optional_columns(trips):
    data = trips.drop_columns(["member_id"])
    data = _replace(data, "duration_s", data["duration_s"].cast(pa.int32()))
    out = TRIPS_SCHEMA.conform(data)
    assert out.column_names == TRIPS_SCHEMA.names
    assert out["duration_s"].type == pa.int64()
    assert out["member_id"].null_count == out.num_rows


def test_conform_rejects_unknown_columns(trips):
    with pytest.raises(SchemaError, match="not in table schema: surprise"):
        TRIPS_SCHEMA.conform(trips.append_column("surprise", pa.array([1] * trips.num_rows)))


def test_conform_rejects_nulls_in_required_columns(trips):
    durations = [None] + trips["duration_s"].to_pylist()[1:]
    with pytest.raises(SchemaError, match="'duration_s' has 1 null"):
        TRIPS_SCHEMA.conform(_replace(trips, "duration_s", pa.array(durations, pa.int64())))


def test_conform_rejects_missing_required_and_bad_casts(trips):
    with pytest.raises(SchemaError, match="required column 'trip_id' is missing"):
        TRIPS_SCHEMA.conform(trips.drop_columns(["trip_id"]))
    with pytest.raises(SchemaError, match="cannot be cast"):
        TRIPS_SCHEMA.conform(_replace(trips, "fare_gbp", pa.array(["£1"] * trips.num_rows)))


def test_evolution_keeps_field_ids_stable():
    renamed = TRIPS_SCHEMA.rename_column("duration_s", "duration_seconds")
    added = renamed.add_column("bike_type", "string")
    assert renamed.by_name("duration_seconds").id == TRIPS_SCHEMA.by_name("duration_s").id
    assert added.by_name("bike_type").id == TRIPS_SCHEMA.highest_field_id + 1
    assert not added.by_name("bike_type").required
    assert (renamed.schema_id, added.schema_id) == (1, 2)


def test_invalid_schemas_and_changes_are_rejected():
    with pytest.raises(SchemaError, match="unsupported type"):
        Field(1, "x", "decimal")
    with pytest.raises(SchemaError, match="duplicate column names"):
        Schema(0, (Field(1, "a", "long"), Field(2, "a", "long")))
    with pytest.raises(SchemaError, match="duplicate field ids"):
        Schema(0, (Field(1, "a", "long"), Field(1, "b", "long")))
    with pytest.raises(SchemaError, match="already exists"):
        TRIPS_SCHEMA.add_column("trip_id", "string")
    with pytest.raises(SchemaError, match="already exists"):
        TRIPS_SCHEMA.rename_column("bike_id", "trip_id")
    with pytest.raises(SchemaError, match="unknown column"):
        TRIPS_SCHEMA.by_name("nope")


def test_schema_round_trips_through_dict():
    assert Schema.from_dict(TRIPS_SCHEMA.to_dict()) == TRIPS_SCHEMA
