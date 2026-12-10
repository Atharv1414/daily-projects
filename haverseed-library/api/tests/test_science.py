import pytest
from hypothesis import given
from hypothesis import strategies as st

from haverseed_library.science import (
    chance_of_at_least,
    crossing_risk,
    germination_now,
    seeds_to_sow,
    wilson_interval,
)


def test_wilson_interval_known_value_and_edges():
    low, high = wilson_interval(45, 50)
    assert low == pytest.approx(0.786, abs=0.001)
    assert high == pytest.approx(0.957, abs=0.001)
    assert wilson_interval(0, 0) == (0.0, 1.0)
    assert wilson_interval(20, 20)[1] == pytest.approx(1.0)
    assert wilson_interval(20, 20)[0] > 0.8


def test_seed_ages_slowly_then_quickly():
    assert germination_now(0.9, 0, 5) == 0.9
    assert germination_now(0.9, 5, 5) == pytest.approx(0.45)
    first_year = 0.9 - germination_now(0.9, 1, 5)
    fifth_year = germination_now(0.9, 4, 5) - germination_now(0.9, 5, 5)
    assert fifth_year > 3 * first_year
    assert germination_now(0.9, -1, 5) == 0.9
    with pytest.raises(ValueError):
        germination_now(0.9, 1, 0)


def test_chance_matches_a_hand_calculation():
    # Two or more of three at 50%: (3 + 1) / 8.
    assert chance_of_at_least(2, 3, 0.5) == pytest.approx(0.5)
    assert chance_of_at_least(0, 0, 0.5) == 1
    assert chance_of_at_least(4, 3, 1.0) == 0


@given(st.integers(1, 30), st.floats(0.2, 1.0))
def test_seeds_to_sow_is_the_smallest_number_that_works(plants, germination):
    sown = seeds_to_sow(plants, germination)
    if sown == 200:
        return
    assert chance_of_at_least(plants, sown, germination) >= 0.9
    assert sown == plants or chance_of_at_least(plants, sown - 1, germination) < 0.9


def test_dead_seed_hits_the_limit():
    assert seeds_to_sow(5, 0.0) == 200
    assert seeds_to_sow(0, 0.5) == 0


BEE = {"pollination": "insect", "isolation_m": 500, "min_plants": 12}


@pytest.mark.parametrize(
    ("plants", "nearest", "protected", "level", "reasons"),
    [
        (12, None, False, "true", 0),
        (12, 500, False, "true", 0),
        (12, 499, False, "check", 1),
        (12, 249, False, "crossed", 1),
        (12, 10, True, "true", 0),
        (3, None, False, "check", 1),
        (3, 10, False, "crossed", 2),
    ],
)
def test_insect_pollinated_crops(plants, nearest, protected, level, reasons):
    verdict = crossing_risk(**BEE, plants=plants, nearest_m=nearest, protected=protected)
    assert (verdict.level, len(verdict.reasons)) == (level, reasons)
    assert verdict.to_shelf == (level == "true")


def test_self_pollinating_crops_are_never_assumed_crossed():
    verdict = crossing_risk(
        pollination="self", isolation_m=5, min_plants=6, plants=1, nearest_m=0, protected=False
    )
    assert verdict.level == "check"
    assert "1 plant." in verdict.reasons[1]
