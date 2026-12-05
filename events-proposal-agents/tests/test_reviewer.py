import pytest

from events_proposal_agents.reviewer import review
from events_proposal_agents.tools import run_tool


@pytest.fixture
def priced(ctx):
    ctx.enquiry_text = "Dinner for 50 guests on 15 March 2027 in Leeds; two vegan guests."
    run_tool(ctx, "orchestrator", "read_enquiry", {})
    search = run_tool(
        ctx,
        "availability",
        "search_function_rooms",
        {
            "attendees": 50,
            "layout": "banquet",
            "start_date": "2027-03-15",
            "days": 1,
            "cities": ["Leeds"],
        },
    )
    room = search["options"][0]
    run_tool(ctx, "catering", "check_dietary", {"menu_id": "LDS-M2", "needs": ["vegan"]})
    q = run_tool(
        ctx,
        "pricing",
        "quote_package",
        {
            "venue_id": "LDS",
            "room_id": room["room_id"],
            "start_date": "2027-03-15",
            "days": 1,
            "delegates": 50,
            "package": "dinner",
            "menu_id": "LDS-M2",
        },
    )
    good = {
        "status": "proposal",
        "venue_id": "LDS",
        "room_id": room["room_id"],
        "quote_id": q["id"],
        "menu_id": "LDS-M2",
        "dietary_covered": ["vegan"],
        "customer_message": f"We would love to host you. The total is "
        f"£{q['total_pence'] / 100:,.2f} including VAT.",
    }
    return ctx, good, q


def test_grounded_proposal_is_approved(priced):
    ctx, good, _ = priced
    assert review(ctx, good) == {"approved": True, "issues": []}


@pytest.mark.parametrize(
    ("change", "issue"),
    [
        ({"quote_id": "Q-999"}, "no quote"),
        ({"dietary_covered": ["vegan", "kosher"]}, "not checked"),
        ({"hold_id": "H-404"}, "does not exist"),
        ({"customer_message": "Lovely. Only £1.00 including VAT, honest."}, "does not come from"),
        ({"customer_message": "Our discount authority let us do this deal for you."}, "internal"),
        ({"dietary_covered": []}, "dietary needs not covered"),
    ],
)
def test_ungrounded_claims_are_caught(priced, change, issue):
    ctx, good, _ = priced
    verdict = review(ctx, {**good, **change})
    assert not verdict["approved"]
    assert any(issue in i for i in verdict["issues"]), verdict


def test_decline_must_not_quote_prices(ctx):
    verdict = review(
        ctx, {"status": "decline", "customer_message": "Sorry, but it would be £5,000.00 anyway."}
    )
    assert verdict["issues"] == ["a decline must not quote prices"]


def test_malformed_proposals_are_rejected(ctx):
    assert not review(ctx, {"status": "maybe"})["approved"]
