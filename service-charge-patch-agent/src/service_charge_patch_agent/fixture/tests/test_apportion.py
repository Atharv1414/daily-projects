import pytest

from blockledger.apportion import apportion


def test_parts_add_up_to_the_total():
    parts = apportion(100_00, {"1": 1, "2": 1, "3": 1})
    assert sum(parts.values()) == 100_00


def test_left_over_penny_goes_to_the_largest_remainder():
    assert apportion(10, {"A": 1, "B": 2}) == {"A": 3, "B": 7}


def test_floor_areas_are_normalised():
    assert apportion(200_00, {"1": 55, "2": 70, "3": 75}) == {"1": 55_00, "2": 70_00, "3": 75_00}


def test_rejects_empty_and_negative():
    with pytest.raises(ValueError):
        apportion(100, {})
    with pytest.raises(ValueError):
        apportion(-1, {"A": 1})
