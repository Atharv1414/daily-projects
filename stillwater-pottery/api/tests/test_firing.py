"""The heatwork model, including the shared fixtures the website also checks."""

from __future__ import annotations

import math

import pytest
from hypothesis import given
from hypothesis import settings as hyp_settings
from hypothesis import strategies as st

from stillwater_api.errors import ValidationError
from stillwater_api.firing import (
    Segment,
    cone_equivalent,
    cone_for_heatwork,
    cone_number,
    cone_thresholds,
    evaluate,
    heatwork_of_ramp,
    suggested_programme,
    temperature_for_cone,
)


def ramp(to_c: float, rate: float, hold: float = 0.0) -> Segment:
    return Segment(to_c=to_c, rate_c_per_hour=rate, hold_minutes=hold)


def test_reference_ramp_lands_exactly_on_its_cone(contract):
    """The calibration contract: the published cone temperature at 60 C/h bends that
    cone and nothing hotter."""
    for cone in contract.cones:
        assessment = evaluate([ramp(cone.temperature_c, 60)], contract, glaze_firing=False)
        assert assessment.cone_reached == cone.cone
        assert assessment.cone_equivalent == pytest.approx(cone_number(cone.cone), abs=0.02)


def test_a_faster_ramp_needs_a_hotter_peak(contract):
    slow = temperature_for_cone(contract, "6", 15)
    standard = temperature_for_cone(contract, "6", 60)
    fast = temperature_for_cone(contract, "6", 150)
    assert slow < standard < fast
    assert standard == pytest.approx(1222.0, abs=0.5)
    # The Orton tables put about 30 C between the slowest and fastest ramps.
    assert 20 <= fast - slow <= 40


def test_a_hold_earns_heatwork_without_extra_temperature(contract):
    without = evaluate([ramp(600, 100), ramp(1200, 60)], contract, glaze_firing=False)
    with_hold = evaluate([ramp(600, 100), ramp(1200, 60, 120)], contract, glaze_firing=False)
    assert with_hold.peak_c == without.peak_c
    assert with_hold.heatwork > without.heatwork
    assert with_hold.cone_equivalent > without.cone_equivalent
    assert with_hold.cone_reached == "6" and without.cone_reached == "5"


def test_cone_equivalent_is_interpolated_between_bending_points(contract):
    thresholds = cone_thresholds()
    midpoint = math.exp((math.log(thresholds["5"]) + math.log(thresholds["6"])) / 2)
    assert cone_equivalent(contract, midpoint) == pytest.approx(5.5, abs=0.01)
    assert cone_equivalent(contract, thresholds["6"]) == pytest.approx(6.0, abs=0.01)
    assert cone_equivalent(contract, 0.0) < cone_number(contract.cones[0].cone)


def test_cone_numbers_read_the_potters_way():
    assert cone_number("06") == -6
    assert cone_number("08") == -8
    assert cone_number("6") == 6
    assert cone_number("10") == 10


def test_a_cool_firing_reaches_no_cone_and_says_so(contract):
    assessment = evaluate([ramp(600, 100), ramp(900, 60)], contract)
    assert assessment.cone_reached is None
    assert cone_for_heatwork(contract, 0.0) is None
    assert "no_cone" in {warning.code for warning in assessment.warnings}


def test_racing_through_the_quartz_inversion_is_flagged(contract):
    assessment = evaluate([ramp(600, 250), ramp(1222, 150, 20)], contract)
    codes = {warning.code for warning in assessment.warnings}
    assert "quartz_inversion_rate" in codes
    flagged = next(w for w in assessment.warnings if w.code == "quartz_inversion_rate")
    assert flagged.segment == 1
    assert "573" not in flagged.message  # the message quotes the range, not the midpoint


def test_a_slow_climb_through_the_inversion_passes(contract):
    assessment = evaluate([ramp(600, 100), ramp(1222, 150, 20)], contract)
    assert {warning.code for warning in assessment.warnings} == set()


def test_a_glaze_firing_wants_a_soak(contract):
    quick = evaluate([ramp(600, 100), ramp(1222, 60)], contract, glaze_firing=True)
    assert "short_soak" in {warning.code for warning in quick.warnings}
    bisque = evaluate([ramp(600, 100), ramp(999, 60)], contract, glaze_firing=False)
    assert "short_soak" not in {warning.code for warning in bisque.warnings}


def test_margin_says_how_far_past_the_cone_the_peak_sits(contract):
    hot = evaluate([ramp(600, 100), ramp(1240, 60, 15)], contract)
    assert hot.cone_margin_c > 0
    held = evaluate([ramp(600, 100), ramp(1200, 60, 120)], contract)
    assert held.cone_margin_c < 0  # cone 6 earned below the cone 6 temperature


@pytest.mark.parametrize(
    ("segments", "message"),
    [
        ([], "at least one segment"),
        ([ramp(1222, 0)], "ramp rate"),
        ([ramp(1222, 900)], "limit"),
        ([ramp(1400, 60)], "ceiling"),
        ([ramp(1222, 60, -5)], "holds run"),
        ([ramp(1222, 60, 500)], "holds run"),
        ([ramp(900, 60), ramp(600, 60)], "downwards"),
    ],
)
def test_nonsense_programmes_are_refused(contract, segments, message):
    with pytest.raises(ValidationError) as caught:
        evaluate(segments, contract)
    assert message in str(caught.value)


def test_too_many_segments_is_refused(contract):
    segments = [ramp(100 + 150 * i, 60) for i in range(1, contract.limits.max_segments + 2)]
    with pytest.raises(ValidationError):
        evaluate(segments, contract)


def test_a_flat_ramp_contributes_nothing(contract):
    heat, minutes = heatwork_of_ramp(contract, 900, 900, 60)
    assert (heat, minutes) == (0.0, 0.0)
    below_floor, _ = heatwork_of_ramp(contract, 20, 400, 60)
    assert below_floor == 0.0  # nothing happens to clay below the floor


def test_suggested_programme_is_sound_for_every_cone(contract):
    for cone in contract.cones:
        segments = suggested_programme(contract, cone.cone)
        assessment = evaluate(segments, contract, glaze_firing=True)
        assert assessment.cone_reached == cone.cone, cone.cone
        assert assessment.warnings == (), [w.code for w in assessment.warnings]
        assert 4 < assessment.total_hours < 24


def test_shared_fixtures_match_the_model(contract, firing_cases):
    """These exact numbers are asserted by the website's tests too."""
    assert firing_cases["contract_version"] == contract.version
    for case in firing_cases["cases"]:
        segments = [Segment(**segment) for segment in case["segments"]]
        assessment = evaluate(segments, contract, glaze_firing=case["glaze_firing"])
        expected = case["expected"]
        assert assessment.peak_c == expected["peak_c"], case["name"]
        assert assessment.total_minutes == pytest.approx(expected["total_minutes"]), case["name"]
        assert assessment.cone_reached == expected["cone_reached"], case["name"]
        assert assessment.cone_equivalent == pytest.approx(expected["cone_equivalent"], abs=0.01), (
            case["name"]
        )
        assert [w.code for w in assessment.warnings] == expected["warnings"], case["name"]


def test_shared_fixtures_cover_the_interesting_cases(firing_cases):
    names = {case["name"] for case in firing_cases["cases"]}
    assert len(names) == len(firing_cases["cases"]) >= 6
    assert any("rushed" in name for name in names)


@hyp_settings(max_examples=40, deadline=None)
@given(
    peak=st.floats(min_value=700, max_value=1290),
    rate=st.floats(min_value=20, max_value=200),
    hold=st.floats(min_value=0, max_value=120),
)
def test_heatwork_rises_with_every_dimension(peak, rate, hold):
    """Hotter, slower or longer can only ever earn more heatwork, never less."""
    from stillwater_api.contract import get_contract

    contract = get_contract()
    base = evaluate([ramp(600, 100), ramp(peak, rate, hold)], contract, glaze_firing=False)
    hotter = evaluate([ramp(600, 100), ramp(peak + 5, rate, hold)], contract, glaze_firing=False)
    slower = evaluate([ramp(600, 100), ramp(peak, rate * 0.8, hold)], contract, glaze_firing=False)
    longer = evaluate([ramp(600, 100), ramp(peak, rate, hold + 10)], contract, glaze_firing=False)
    assert hotter.heatwork > base.heatwork
    assert slower.heatwork > base.heatwork
    assert longer.heatwork > base.heatwork
    assert hotter.cone_equivalent >= base.cone_equivalent
