"""The shared contract must match what the code really does right now."""

from __future__ import annotations

import json

from worktop_designer import catalogue
from worktop_designer.contract import CONTRACT, record_contract


def test_recorded_contract_is_fresh(tmp_path):
    fresh = record_contract(tmp_path / "contract.json")
    recorded = json.loads(CONTRACT.read_text())
    assert recorded == json.loads(json.dumps(fresh)), (
        "contract/contract.json is stale: run `ashgrove export-contract` and commit it"
    )


def test_contract_covers_valid_and_invalid_designs():
    recorded = json.loads(CONTRACT.read_text())
    cases = recorded["pricing_cases"]
    assert sum(c["expected"]["ok"] for c in cases) >= 6
    codes = {p["code"] for c in cases if not c["expected"]["ok"] for p in c["expected"]["problems"]}
    assert len(codes) >= 10
    assert recorded["catalogue"] == json.loads(json.dumps(catalogue.as_dict()))
    assert recorded["week_full"]["status"] == 409 and recorded["booking"]["status"] == 201
