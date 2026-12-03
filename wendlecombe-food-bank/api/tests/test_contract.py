"""The JSON contract the web app replays must match what the API really returns."""

import json

from wendlecombe_food_bank.cli import CONTRACT, record_contract


def test_recorded_contract_matches_the_api(tmp_path):
    fresh = record_contract(tmp_path / "examples.json")
    committed = json.loads(CONTRACT.read_text())
    assert committed == json.loads(json.dumps(fresh, sort_keys=True)), (
        "contract/examples.json is stale: run `wfb export-contract` and commit it"
    )


def test_contract_covers_every_screen():
    contract = json.loads(CONTRACT.read_text())
    assert {"/shelf", "/stats", "/catalogue", "/vouchers/awaiting"} <= set(contract["examples"])
    assert contract["needs_review"]["status"] == 409
    assert contract["pack"]["status"] == 201
    assert contract["donation"]["response"]["rejected"], "example shows a rejected line"
