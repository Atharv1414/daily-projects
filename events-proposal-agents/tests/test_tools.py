from datetime import date

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from events_proposal_agents.approvals import PolicyApprover
from events_proposal_agents.errors import ToolInputError, ToolNotAllowed
from events_proposal_agents.inventory import Inventory
from events_proposal_agents.tools import TOOLS, RunContext, run_tool


def quote(ctx, **kw):
    args = {
        "venue_id": "LDS",
        "room_id": "LDS-MILL",
        "start_date": "2027-03-15",
        "days": 1,
        "delegates": 50,
        "package": "day_conference",
        "bedrooms": 0,
    }
    args.update(kw)
    return run_tool(ctx, "pricing", "quote_package", args)


def test_allowlist_is_per_role(ctx):
    with pytest.raises(ToolNotAllowed):
        run_tool(ctx, "availability", "quote_package", {})
    with pytest.raises(ToolNotAllowed):
        run_tool(ctx, "orchestrator", "apply_discount", {})


def test_inputs_are_validated_before_anything_runs(ctx):
    with pytest.raises(ToolInputError, match="attendees"):
        run_tool(
            ctx,
            "availability",
            "search_function_rooms",
            {"attendees": 0, "layout": "theatre", "start_date": "2027-03-15", "days": 1},
        )
    with pytest.raises(ToolInputError):
        run_tool(
            ctx,
            "availability",
            "search_function_rooms",
            {
                "attendees": 10,
                "layout": "theatre",
                "start_date": "2027-03-15",
                "days": 1,
                "sneaky": True,
            },
        )
    assert ctx.evidence == []


def test_search_returns_snuggest_free_rooms(ctx):
    out = run_tool(
        ctx,
        "availability",
        "search_function_rooms",
        {"attendees": 30, "layout": "classroom", "start_date": "2027-02-02", "days": 1},
    )
    spare = [o["spare_seats"] for o in out["options"]]
    assert spare == sorted(spare) and all(s >= 0 for s in spare)


def test_quote_adds_minimum_spend_top_up_and_vat(ctx):
    q = quote(ctx, delegates=10)
    labels = [line["label"] for line in q["lines"]]
    assert any("Minimum spend" in label for label in labels)
    assert q["subtotal_pence"] == 150_000  # Mill Room minimum spend
    assert q["total_pence"] == 180_000 and q["deposit_pence"] == 45_000


def test_discount_within_authority_needs_no_approval(ctx):
    base = quote(ctx)
    out = run_tool(
        ctx,
        "pricing",
        "apply_discount",
        {"quote_id": base["id"], "percent": 10, "reason": "charity"},
    )
    assert out["applied"] and ctx.approvals == []
    assert out["subtotal_pence"] == base["subtotal_pence"] - base["subtotal_pence"] // 10


def test_discount_above_authority_asks_and_respects_a_no():
    ctx = RunContext(Inventory.seeded(), PolicyApprover(max_discount=12), date(2026, 12, 7))
    base = quote(ctx)
    out = run_tool(
        ctx,
        "pricing",
        "apply_discount",
        {"quote_id": base["id"], "percent": 15, "reason": "repeat"},
    )
    assert not out["applied"] and ctx.approvals[0]["approved"] is False


def test_discount_above_ceiling_is_refused_without_asking(ctx):
    base = quote(ctx)
    out = run_tool(
        ctx,
        "pricing",
        "apply_discount",
        {"quote_id": base["id"], "percent": 50, "reason": "please"},
    )
    assert not out["applied"] and ctx.approvals == []


def test_hold_needs_approval_and_blocks_double_booking():
    ctx = RunContext(Inventory.seeded(), PolicyApprover(approve_holds=False), date(2026, 12, 7))
    args = {"venue_id": "LDS", "room_id": "LDS-MILL", "start_date": "2027-03-15", "days": 1}
    assert run_tool(ctx, "orchestrator", "place_provisional_hold", args)["held"] is False
    ctx.approver = PolicyApprover()
    first = run_tool(ctx, "orchestrator", "place_provisional_hold", args)
    second = run_tool(ctx, "orchestrator", "place_provisional_hold", args)
    assert first["held"] and not second["held"]


def test_dietary_check_reports_gaps(ctx):
    out = run_tool(
        ctx, "catering", "check_dietary", {"menu_id": "LDS-M1", "needs": ["vegan", "vegetarian"]}
    )
    assert out["covered"] == ["vegetarian"] and out["not_covered"] == ["vegan"]


def test_every_tool_has_a_schema_without_titles():
    for tool in TOOLS.values():
        schema = tool.schema()
        assert schema["input_schema"]["type"] == "object" and "title" not in schema["input_schema"]


@settings(max_examples=60, deadline=None)
@given(
    st.integers(1, 80),
    st.integers(1, 3),
    st.integers(0, 20),
    st.sampled_from(["day_conference", "residential_conference", "dinner"]),
)
def test_quote_totals_always_add_up(delegates, days, bedrooms, package):
    ctx = RunContext(Inventory.seeded(), PolicyApprover(), date(2026, 12, 7))
    q = quote(
        ctx,
        delegates=delegates,
        days=days,
        bedrooms=bedrooms,
        package=package,
        menu_id="LDS-M2" if package != "day_conference" else None,
    )
    assert q["subtotal_pence"] == sum(line["pence"] for line in q["lines"])
    assert q["total_pence"] == q["subtotal_pence"] + q["vat_pence"]
    assert 0 < q["deposit_pence"] < q["total_pence"]
