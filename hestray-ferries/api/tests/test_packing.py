from __future__ import annotations

import itertools

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from hestray_api.packing import GAP, Item, pack, positions
from hestray_api.ship import LANES, Lane

SMALL = (Lane(1, 1200, 200), Lane(2, 1500, 400))


def item(key: str, length: int, height: int = 150, board: int = 0, alight: int = 1) -> Item:
    return Item(key, length, height, board, alight)


def by_hand(lanes, items) -> bool:
    """Tries every way of giving each vehicle a lane."""
    for choice in itertools.product(lanes, repeat=len(items)):
        if all(i.height <= lane.height for i, lane in zip(items, choice, strict=True)) and all(
            sum(
                i.space
                for i, lane in zip(items, choice, strict=True)
                if lane is this and leg in i.legs
            )
            <= this.length
            for this in lanes
            for leg in (0, 1)
        ):
            return True
    return False


def check_legal(lanes, items, places) -> None:
    by_number = {lane.number: lane for lane in lanes}
    assert set(places) == {i.key for i in items}
    for i in items:
        assert i.height <= by_number[places[i.key]].height
    for lane in lanes:
        for leg in (0, 1):
            used = sum(i.space for i in items if places[i.key] == lane.number and leg in i.legs)
            assert used <= lane.length


JOURNEYS = st.sampled_from([(0, 1), (0, 2), (1, 2)])
ITEMS = st.lists(
    st.tuples(st.integers(20, 130), st.sampled_from([150, 300]), JOURNEYS), max_size=7
).map(lambda rows: [item(str(n), ln * 10, h, *j) for n, (ln, h, j) in enumerate(rows)])


@settings(max_examples=300, deadline=None)
@given(ITEMS)
def test_agrees_with_trying_everything(items):
    answer = pack(SMALL, items)
    assert answer.status != "unsure"
    assert answer.fits == by_hand(SMALL, items)
    if answer.fits:
        check_legal(SMALL, items, answer.lanes)


@settings(max_examples=100, deadline=None)
@given(ITEMS)
def test_nobody_has_to_drive_over_anybody_else(items):
    """Every vehicle that leaves at a stop has a clear run to the ramp."""
    answer = pack(SMALL, items)
    if not answer.fits:
        return
    lengths = {lane.number: lane.length for lane in SMALL}
    alights = {i.key: i.alight for i in items}
    for leg in (0, 1):
        for a, b in itertools.combinations(positions(items, answer.lanes, leg), 2):
            if a.lane != b.lane:
                continue
            deep, near = sorted((a, b), key=lambda s: s.start)
            assert deep.start + deep.length + GAP <= near.start
            assert alights[deep.key] >= alights[near.key]
            assert near.start + near.length <= lengths[near.lane]


def test_a_through_vehicle_does_not_move_at_the_middle_port():
    items = [item("through", 400, alight=2), item("off", 400), item("on", 600, board=1, alight=2)]
    places = {"through": 2, "off": 2, "on": 2}
    first = {s.key: s.start for s in positions(items, places, 0)}
    second = {s.key: s.start for s in positions(items, places, 1)}
    assert first == {"through": 0, "off": 440}
    assert second == {"through": 0, "on": 440}


def test_space_freed_at_the_middle_port_is_sold_again():
    lane = (Lane(1, 500, 200),)
    assert pack(lane, [item("a", 450), item("b", 450, board=1, alight=2)]).fits
    assert pack(lane, [item("a", 450), item("b", 450)]).status == "full"


def test_enough_metres_is_not_enough():
    # Each car needs a lane to itself. Ten metres are free, but in two pieces of five.
    lanes = (Lane(1, 1100, 400), Lane(2, 1100, 400))
    cars = [item("a", 560), item("b", 560)]
    assert pack(lanes, cars).fits
    assert pack(lanes, [*cars, item("c", 560)]).status == "full"


def test_moves_others_when_that_makes_room():
    lanes = (Lane(1, 1000, 200), Lane(2, 1000, 400))
    answer = pack(lanes, [item("low", 860), item("tall", 860, 300)], {"low": 2})
    assert answer.lanes == {"low": 1, "tall": 2}


def test_leaves_everybody_alone_when_it_can():
    current = {"a": 3, "b": 2}
    answer = pack(LANES, [item("a", 450), item("b", 450), item("new", 450)], current)
    assert {k: answer.lanes[k] for k in current} == current


def test_says_unsure_instead_of_guessing():
    lanes = (Lane(1, 1100, 400), Lane(2, 1100, 400))
    three = [item(str(n), 560) for n in range(3)]
    assert pack(lanes, three, limit=0).status == "unsure"
    assert pack(lanes, three).status == "full"


@pytest.mark.parametrize("height", [226, 300, 440])
def test_tall_vehicles_only_go_in_the_high_lanes(height):
    assert pack(LANES, [item("t", 600, height)]).lanes["t"] in {2, 3}


def test_an_empty_deck_fits():
    assert pack(LANES, []).fits
