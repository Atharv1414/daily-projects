import pytest

from fault_desk_agent.catalogue import load
from fault_desk_agent.world import BREAKS, break_network, build

TOOLS = {t.name: t for t in load()}


def test_the_network_is_the_same_every_time_and_healthy():
    assert build().tables == build().tables
    world = build()
    assert len(world.rows("lines")) == 128
    assert all(p["offline"] == 0 for p in world.rows("pon_ports"))
    assert all(s["state"] == "up" for s in world.rows("sessions"))


def test_looking_does_not_let_you_change_anything():
    world = build()
    world.rows("onts")[0]["state"] = "stolen"
    assert world.rows("onts")[0]["state"] == "online"


def test_a_cut_fibre_takes_down_one_port_and_the_crew_brings_it_back():
    world = build()
    line = break_network(world, "fibre_cut", "C0033")
    assert world.one("pon_ports", port_id=line["port_id"])["offline"] == 8
    assert sum(o["state"] == "offline" for o in world.rows("onts")) == 8
    args = {"site_id": line["site_id"], "port_id": line["port_id"]}
    result = world.run(TOOLS["dispatch_field_crew"], args)
    assert result["effect"] == "the problem has cleared"
    assert world.one("pon_ports", port_id=line["port_id"])["offline"] == 0


def test_the_right_repair_in_the_wrong_place_does_nothing():
    world = build()
    break_network(world, "fibre_cut", "C0033")
    wrong = {"site_id": "WEN", "port_id": "P-WEN-1-1"}
    assert world.run(TOOLS["dispatch_field_crew"], wrong)["effect"] == "no change seen"
    assert world.actions == [("dispatch_field_crew", wrong)]


@pytest.mark.parametrize("kind", [k for k in BREAKS if k != "nothing_found"])
def test_every_fault_leaves_a_trace(kind):
    world = build()
    break_network(world, kind, "C0040")
    assert world.tables != build().tables
