from math import factorial

import numpy as np
import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from energy_failure_demand_case import staffing
from energy_failure_demand_case.staffing import agents_needed, erlang_a, fte, simulate


@pytest.mark.parametrize(
    ("per_hour", "minutes", "agents"), [(30, 9, 5), (120, 10, 21), (300, 9, 40)]
)
def test_formula_matches_a_simulation(per_hour, minutes, agents):
    exact, played = erlang_a(per_hour, minutes, agents), simulate(per_hour, minutes, agents)
    assert exact.answered_in_time == pytest.approx(played.answered_in_time, abs=0.02)
    assert exact.abandoned == pytest.approx(played.abandoned, abs=0.012)
    assert exact.waits == pytest.approx(played.waits, abs=0.025)
    assert exact.occupancy == pytest.approx(played.occupancy, abs=0.015)


def test_endless_patience_gives_the_textbook_erlang_c():
    # Nobody hangs up, so the older formula applies. 10 erlangs of work, 12 advisers.
    load, n = 10, 12
    queue = load**n / factorial(n) * n / (n - load)
    erlang_c = queue / (sum(load**j / factorial(j) for j in range(n)) + queue)
    assert erlang_a(60, 10, n, patience_minutes=1e6).waits == pytest.approx(erlang_c, abs=0.002)


@settings(max_examples=60, deadline=None)
@given(st.floats(1, 600), st.floats(2, 20), st.integers(1, 90))
def test_queue_results_are_possible_and_improve_with_staff(per_hour, minutes, agents):
    q, better = erlang_a(per_hour, minutes, agents), erlang_a(per_hour, minutes, agents + 1)
    for value in (q.answered_in_time, q.abandoned, q.waits, q.occupancy):
        assert -1e-6 <= value <= 1 + 1e-6
    assert better.answered_in_time >= q.answered_in_time - 1e-6
    assert better.abandoned <= q.abandoned + 1e-6


@pytest.mark.parametrize(("per_hour", "minutes"), [(6, 9), (80, 11), (400, 8.5)])
def test_agents_needed_is_the_fewest_that_will_do(per_hour, minutes):
    n = agents_needed(per_hour, minutes)
    assert erlang_a(per_hour, minutes, n).answered_in_time >= 0.8
    assert n == 1 or erlang_a(per_hour, minutes, n - 1).answered_in_time < 0.8


def test_no_calls_need_no_one():
    assert agents_needed(0, 9) == 0
    assert erlang_a(0, 9, 3).answered_in_time == 1


@pytest.mark.parametrize("bad", [(-1, 9, 3), (10, 0, 3), (10, 9, 0)])
def test_impossible_inputs_are_refused(bad):
    with pytest.raises(ValueError):
        erlang_a(*bad)


def test_smaller_queues_are_less_efficient(results):
    full = fte(results.profile)
    assert fte(results.profile, volume=0.8) > 0.8 * full


def test_profile_accounts_for_every_call(results):
    p = results.profile
    calls = (p.calls_per_hour / 2 * p.days[:, :, None]).sum()
    assert calls == pytest.approx((results.contacts["channel"] == "phone").sum())


def test_the_lookup_curve_is_close_to_the_full_model(results):
    curve = results.base.curve
    for volume, minutes in ((0.83, 1.0), (0.8, 1.07), (0.95, 1.07)):
        exact = fte(results.profile, volume, minutes)
        assert float(curve(volume * minutes)) == pytest.approx(exact, abs=0.6)


def test_the_curve_wont_guess_outside_its_range(results):
    with pytest.raises(ValueError):
        results.base.curve(np.array([0.9, 0.1]))


def test_scaling_must_make_sense(results):
    with pytest.raises(ValueError):
        staffing.fte(results.profile, minutes=0)
