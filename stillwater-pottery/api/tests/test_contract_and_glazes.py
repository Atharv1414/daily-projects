"""The rulebook loader and the glaze library."""

from __future__ import annotations

import json

import pytest

from stillwater_api.contract import load_contract
from stillwater_api.errors import ContractError
from stillwater_api.glazes import Glaze, build_library, predict_layer


def write_rules(tmp_path, **changes):
    from stillwater_api.contract import contract_path

    raw = json.loads(contract_path().read_text(encoding="utf-8"))
    raw.update(changes)
    path = tmp_path / "rules.json"
    path.write_text(json.dumps(raw), encoding="utf-8")
    return path


def test_the_real_rulebook_loads(contract):
    assert contract.version == 1
    assert contract.cone("6").temperature_c == 1222
    assert contract.kiln("walter").capacity_litres == 220
    assert contract.cone_order("06") < contract.cone_order("6")


def test_unknown_cones_and_kilns_are_errors(contract):
    with pytest.raises(ContractError):
        contract.cone("42")
    with pytest.raises(ContractError):
        contract.kiln("hob")
    with pytest.raises(ContractError):
        contract.cone_order("42")


def test_a_future_rulebook_version_is_refused(tmp_path):
    with pytest.raises(ContractError, match="version"):
        load_contract(write_rules(tmp_path, version=2))


def test_cones_must_be_listed_coolest_first(tmp_path):
    cones = [
        {"cone": "6", "temperature_c": 1222, "use": "x"},
        {"cone": "06", "temperature_c": 999, "use": "y"},
    ]
    with pytest.raises(ContractError, match="coolest first"):
        load_contract(write_rules(tmp_path, cones=cones))


def test_a_kiln_rated_to_an_unknown_cone_is_refused(tmp_path):
    kilns = [
        {
            "id": "ghost",
            "name": "Ghost",
            "description": "",
            "capacity_litres": 50,
            "max_cone": "15",
        }
    ]
    with pytest.raises(ContractError, match="unknown cone"):
        load_contract(write_rules(tmp_path, kilns=kilns))


def test_broken_json_is_reported_not_swallowed(tmp_path):
    path = tmp_path / "rules.json"
    path.write_text("{not json", encoding="utf-8")
    with pytest.raises(ContractError, match="valid JSON"):
        load_contract(path)


def test_the_library_is_deterministic_and_plausible():
    first = build_library()
    assert first == build_library()
    assert len(first) >= 35
    assert len({glaze.id for glaze in first}) == len(first)
    for glaze in first:
        assert glaze.colour.startswith("#") and len(glaze.colour) == 7
        assert 0 <= glaze.opacity <= 1
        assert glaze.cones, glaze.id
        assert abs(glaze.flux + glaze.stabiliser + glaze.glass - 1.0) < 0.02


def test_iron_bases_only_take_iron_and_rutile():
    tenmoku = [glaze for glaze in build_library() if glaze.base == "tenmoku"]
    assert {glaze.colourant for glaze in tenmoku} == {"none", "red iron oxide", "rutile"}


def test_copper_and_manganese_glazes_are_not_food_safe():
    for glaze in build_library():
        if glaze.colourant in {"copper carbonate", "manganese dioxide"}:
            assert not glaze.food_safe, glaze.id
    assert any(glaze.food_safe for glaze in build_library())


def test_matt_glazes_are_not_offered_as_food_safe():
    for glaze in build_library():
        if glaze.finish == "matt":
            assert not glaze.food_safe


def test_glaze_round_trips_through_a_document():
    glaze = build_library()[0]
    restored = Glaze.from_document(glaze.to_document())
    assert restored == glaze


def library_by_id():
    return {glaze.id: glaze for glaze in build_library()}


def test_layering_two_matt_glazes_warns_about_crawling():
    glazes = library_by_id()
    prediction = predict_layer(glazes["dolomite-matt-none"], glazes["dolomite-matt-red"], "6")
    assert prediction.crawl_risk > 0.2
    assert prediction.verdict in {"watch", "no"}
    assert any("crawl" in note for note in prediction.notes)


def test_layering_glossy_fluxy_glazes_warns_about_running():
    glazes = library_by_id()
    prediction = predict_layer(glazes["celadon-none"], glazes["clear-gloss-none"], "6")
    assert prediction.run_risk > 0.5
    assert any("run" in note for note in prediction.notes)


def test_a_glaze_out_of_its_cone_range_is_refused():
    glazes = library_by_id()
    prediction = predict_layer(glazes["tenmoku-none"], glazes["celadon-none"], "6")
    assert prediction.verdict == "no"
    assert any("not rated" in note for note in prediction.notes)


def test_a_safe_pair_is_called_safe():
    glazes = library_by_id()
    prediction = predict_layer(glazes["satin-white-none"], glazes["satin-white-cobalt"], "6")
    assert prediction.verdict == "good"
    assert prediction.colour.startswith("#")
    assert prediction.notes


def test_the_top_layer_decides_the_finish_when_it_covers():
    glazes = library_by_id()
    covering = predict_layer(glazes["celadon-none"], glazes["dolomite-matt-none"], "6")
    assert covering.finish == "matt"
    transparent = predict_layer(glazes["dolomite-matt-none"], glazes["celadon-none"], "6")
    assert transparent.finish == "matt"  # the thin top layer leaves the base showing
