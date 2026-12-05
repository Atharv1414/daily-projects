from __future__ import annotations

import pytest

from worktop_designer.contract import CASES
from worktop_designer.design import Design, delivery_zone, pieces, validate


@pytest.mark.parametrize(
    ("postcode", "zone"),
    [
        ("S11 8YA", "A"),
        ("s11 8ya", "A"),
        ("DE4 3AG", "A"),
        ("OX4 1AA", "B"),
        ("SW1A 1AA", "B"),
        ("EH1 1YZ", "C"),
        ("G2 3BZ", "C"),
        ("BT1 1AA", None),
        ("KW15 1AA", None),
        ("HELLO", None),
    ],
)
def test_delivery_zones(postcode, zone):
    assert delivery_zone(postcode) == zone


def test_returns_are_shortened_by_the_back_run_depth():
    design = Design.model_validate(
        {
            "shape": "u",
            "postcode": "S1 2HE",
            "runs": [
                {"length": 3000, "depth": 650},
                {"length": 1800, "depth": 600},
                {"length": 1900, "depth": 600},
            ],
        }
    )
    assert [(p.name, p.length, p.depth) for p in pieces(design)] == [
        ("A", 3000, 650),
        ("B", 1150, 600),
        ("C", 1250, 600),
    ]


@pytest.mark.parametrize(("name", "design"), [c for c in CASES if "fitted" not in c[0]])
def test_every_contract_case_validates_as_recorded(name, design):
    from worktop_designer.contract import pricing_cases

    expected = next(c["expected"] for c in pricing_cases() if c["name"] == name)
    problems = validate(Design.model_validate(design))
    if expected["ok"]:
        assert problems == []
    else:
        assert [p.code for p in problems] == [p["code"] for p in expected["problems"]]


def test_several_problems_are_reported_together():
    design = Design.model_validate(
        {
            "shape": "straight",
            "postcode": "BT1 1AA",
            "fitting": True,
            "runs": [{"length": 4500, "depth": 950}],
            "cutouts": [{"kind": "hob", "piece": 0, "offset": 100}],
        }
    )
    codes = [p.code for p in validate(design)]
    assert codes == [
        "depth_out_of_range",
        "piece_too_long",
        "cutout_too_close_to_end",
        "postcode_not_served",
    ]


def test_unknown_fields_are_rejected():
    with pytest.raises(ValueError):
        Design.model_validate(
            {
                "shape": "straight",
                "postcode": "S1 2HE",
                "runs": [{"length": 2000, "depth": 600}],
                "colour": "red",
            }
        )
