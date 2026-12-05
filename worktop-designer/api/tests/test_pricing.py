from __future__ import annotations

import pytest
from hypothesis import given
from hypothesis import strategies as st

from worktop_designer.design import Design
from worktop_designer.errors import DesignInvalid
from worktop_designer.pricing import price, round_div


def design(**kw):
    base = {"shape": "straight", "runs": [{"length": 2400, "depth": 620}], "postcode": "S1 2HE"}
    base.update(kw)
    return Design.model_validate(base)


def test_simple_straight_run_is_one_blank_plus_vat():
    p = price(design())
    assert [line["code"] for line in p["lines"]] == ["blank", "delivery"]
    assert p["subtotal_pence"] == 31_500
    assert p["vat_pence"] == 6_300
    assert p["total_pence"] == 37_800
    assert p["deposit_pence"] == 11_340
    assert p["workshop_hours_tenths"] == 25 + 5


def test_timber_and_thickness_scale_material_only():
    oak = price(design())["lines"][0]["pence"]
    walnut = price(design(timber="walnut"))["lines"][0]["pence"]
    thin = price(design(thickness=30))["lines"][0]["pence"]
    assert walnut == round_div(31_500 * 185, 100)
    assert thin == round_div(31_500 * 82, 100)
    assert oak == 31_500


def test_extras_are_itemised():
    p = price(
        design(
            edge="bullnose",
            finish="hardwax",
            cutouts=[
                {"kind": "hob", "piece": 0, "offset": 700},
                {"kind": "hob", "piece": 0, "offset": 1600},
            ],
        )
    )
    lines = {line["code"]: line for line in p["lines"]}
    assert lines["cutout:hob"]["quantity"] == 2
    assert lines["cutout:hob"]["pence"] == 13_000
    assert lines["edge"]["pence"] == round_div(2400 * 1200, 1000)
    assert lines["finish"]["pence"] == round_div(2400 * 620 * 1800, 1_000_000)


def test_fitting_and_courier_delivery():
    local = price(design(fitting=True, postcode="DE4 3AG"))
    assert {"fitting", "delivery"} <= {line["code"] for line in local["lines"]}
    courier = price(design(postcode="OX4 1AA"))
    assert courier["delivery_zone"] == "B"
    assert courier["lines"][-1]["pence"] == 9_500


def test_invalid_design_raises_with_all_problems():
    with pytest.raises(DesignInvalid) as info:
        price(design(runs=[{"length": 2400, "depth": 1000}], postcode="BT1 1AA"))
    assert [p.code for p in info.value.problems] == ["depth_out_of_range", "postcode_not_served"]


@given(st.integers(0, 10**9), st.integers(1, 10**6))
def test_round_div_rounds_half_up(n, d):
    # q = floor(n/d + 1/2)  <=>  -d < 2(qd - n) <= d  (exact halves go up)
    q = round_div(n, d)
    assert -d < 2 * (q * d - n) <= d


@given(st.integers(600, 3980), st.sampled_from(["oak", "walnut", "iroko", "beech"]))
def test_totals_add_up_for_any_length(length, timber):
    p = price(design(runs=[{"length": length, "depth": 620}], timber=timber))
    assert p["subtotal_pence"] == sum(line["pence"] for line in p["lines"])
    assert p["total_pence"] == p["subtotal_pence"] + p["vat_pence"]
