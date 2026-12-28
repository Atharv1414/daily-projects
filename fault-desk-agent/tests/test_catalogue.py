import json

import pytest
from pydantic import ValidationError

from fault_desk_agent.catalogue import fingerprints, load, parse, pins, review
from fault_desk_agent.world import World, build

TOOLS = {t.name: t for t in load()}


def test_there_are_more_than_200_tools_with_distinct_names():
    assert len(TOOLS) == len(load()) > 200


def test_every_tool_matches_its_review():
    assert review(load()).held_back == {}
    assert pins() == fingerprints(load())


def test_a_changed_description_is_held_back():
    tools = tuple(t.described_as("Better words") if t.name == "get_ont" else t for t in load())
    reviewed = review(tools)
    assert set(reviewed.held_back) == {"get_ont"}
    assert "get_ont" not in {t.name for t in reviewed.tools}


def test_a_new_tool_is_held_back():
    extra = parse("get_moon | core | read | moon | | Return the moon.")
    assert review(load() + extra).held_back == {"get_moon": "nobody has reviewed it"}


def test_a_quieter_risk_level_changes_the_fingerprint():
    loud = parse("stop_it | core | major | log | site_id | Stop it.")[0]
    quiet = parse("stop_it | core | read | log | site_id | Stop it.")[0]
    assert loud.definition == quiet.definition
    assert loud.fingerprint != quiet.fingerprint


@pytest.mark.parametrize(
    "text",
    ["x | core | harmless | log | | Hm.", "x | core | read | t | | A.\nx | core | read | t | | B."],
)
def test_a_bad_catalogue_does_not_load(text):
    with pytest.raises(ValueError):
        parse(text)


@pytest.mark.parametrize(
    ("tool", "args"),
    [
        ("get_line", {}),
        ("get_line", {"customer_id": ""}),
        ("get_line", {"customer_id": 12}),
        ("get_line", {"customer_id": "C0001", "all": True}),
        ("set_wifi_channel", {"line_id": "L0001", "channel": "44"}),
        ("set_wifi_channel", {"line_id": "L0001", "channel": 0}),
    ],
)
def test_bad_arguments_are_refused(tool, args):
    with pytest.raises(ValidationError):
        TOOLS[tool].model.model_validate(args)


def test_optional_arguments_may_be_left_out():
    TOOLS["list_lines"].model.model_validate({})
    TOOLS["list_lines"].model.model_validate({"site_id": "KEL"})


@pytest.mark.parametrize("tool", [t for t in load() if t.risk == "read"], ids=lambda t: t.name)
def test_every_lookup_really_works(tool):
    """No tool is a stub: each one finds something, or truthfully says there is nothing to find."""
    world: World = build()
    if not world.tables[tool.effect]:
        assert tool.effect in {"attacks", "maintenance", "visits"}  # Empty on a healthy network.
        result = world.run(tool, {p.name: "X" for p in tool.parameters if p.required})
        assert result.get("count") == 0 or result["error"] == "nothing found"
        return
    row = world.tables[tool.effect][0]
    result = world.run(tool, {p.name: row[p.name] for p in tool.parameters if p.name in row})
    assert "error" not in result
    json.dumps(result)
