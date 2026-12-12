from __future__ import annotations

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from cargo_bike_courier.errors import InvalidParcel, NoRoute, UnknownPlace
from cargo_bike_courier.network import (
    CLIMB_WEIGHT,
    PLACES,
    STREETS,
    adjacency,
    easiest_route,
    shortest_route,
)
from cargo_bike_courier.pricing import TARIFF, ceil_div, price_for, quote, round_div

PLACE_IDS = [p.id for p in PLACES]


def test_every_place_is_reachable_and_steps_are_never_ridden():
    for a in PLACE_IDS:
        for b in PLACE_IDS:
            if a != b:
                route = easiest_route(a, b)
                assert route.places[0] == a and route.places[-1] == b
    ridden = {leg.street for legs in adjacency().values() for leg in legs}
    assert "Castle Steps" not in ridden


def test_climbing_is_directional():
    up = easiest_route("docks", "heights")
    down = easiest_route("heights", "docks")
    assert up.climb_m > down.climb_m
    assert up.climb_m - up.descent_m == 133 - 3  # net change equals the elevation gap


def test_the_courier_route_avoids_kirk_brow():
    easy = easiest_route("station", "brewery")
    short = shortest_route("station", "brewery")
    assert "Kirk Brow" in [leg.street for leg in short.legs]
    assert "Kirk Brow" not in [leg.street for leg in easy.legs]
    assert easy.distance_m > short.distance_m
    assert easy.climb_m < short.climb_m
    assert easy.effort < short.effort


@given(st.sampled_from(PLACE_IDS), st.sampled_from(PLACE_IDS))
@settings(max_examples=150, deadline=None)
def test_easiest_is_never_worse_on_effort_and_shortest_never_longer(a, b):
    if a == b:
        return
    easy, short = easiest_route(a, b), shortest_route(a, b)
    assert easy.effort <= short.effort + 1e-9
    assert short.distance_m <= easy.distance_m
    assert easy.effort >= easy.distance_m + CLIMB_WEIGHT * easy.climb_m - 1e-9


def test_profile_is_monotonic_in_distance_and_ends_at_destination():
    route = easiest_route("quay", "park")
    profile = route.profile()
    assert profile[0] == (0, 4)
    assert profile[-1] == (route.distance_m, 121)
    assert all(a[0] <= b[0] for a, b in zip(profile, profile[1:], strict=False))


@pytest.mark.parametrize(
    ("a", "b", "error"),
    [
        ("market", "market", NoRoute),
        ("market", "moon", UnknownPlace),
        ("x", "market", UnknownPlace),
    ],
)
def test_bad_routes(a, b, error):
    with pytest.raises(error):
        easiest_route(a, b)


def test_street_endpoints_exist():
    ids = set(PLACE_IDS)
    assert all(s.a in ids and s.b in ids for s in STREETS)


@pytest.mark.parametrize(("n", "d", "expected"), [(5, 10, 1), (4, 10, 0), (15, 10, 2), (0, 7, 0)])
def test_round_div_is_half_up(n, d, expected):
    assert round_div(n, d) == expected


def test_a_worked_price():
    p = price_for(2280, 114, "parcel", 4, "scheduled")
    # 450 base + 23 x 10p distance + 114 x 6p climb + 150 parcel
    assert p.subtotal_pence == 450 + 230 + 684 + 150
    assert p.vat_pence == round_div(p.subtotal_pence * 20, 100)
    assert p.total_pence == p.subtotal_pence + p.vat_pence
    assert p.co2e_saved_g == 570


def test_express_adds_sixty_percent_and_a_flat_fee():
    scheduled = price_for(1000, 0, "envelope", 1, "scheduled")
    express = price_for(1000, 0, "envelope", 1, "express")
    assert express.speed_pence == round_div(scheduled.subtotal_pence * 60, 100) + 300


@pytest.mark.parametrize(
    ("size", "kg", "speed"),
    [
        ("envelope", 3, "scheduled"),
        ("parcel", 0, "scheduled"),
        ("crate", 61, "scheduled"),
        ("sofa", 5, "scheduled"),
        ("parcel", 5, "teleport"),
        ("parcel", True, "scheduled"),
    ],
)
def test_invalid_parcels_are_refused(size, kg, speed):
    with pytest.raises(InvalidParcel):
        price_for(1000, 10, size, kg, speed)


@given(
    distance=st.integers(min_value=1, max_value=20_000),
    climb=st.integers(min_value=0, max_value=500),
    kg=st.integers(min_value=1, max_value=60),
    speed=st.sampled_from(list(TARIFF["speeds"])),
)
def test_price_invariants(distance, climb, kg, speed):
    p = price_for(distance, climb, "crate", kg, speed)
    assert p.total_pence == p.subtotal_pence + p.vat_pence
    assert p.distance_pence == ceil_div(distance, 100) * 10
    heavier = price_for(distance, climb, "crate", min(kg + 1, 60), speed)
    assert heavier.total_pence >= p.total_pence
    assert p.rider_pay_pence < p.subtotal_pence


def test_quote_needs_a_trike_for_crates():
    assert quote("market", "uni", "crate", 30, "scheduled").bike == "trike"
    assert quote("market", "uni", "parcel", 3, "scheduled").bike == "any"
