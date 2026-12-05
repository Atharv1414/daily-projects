"""The reviewer: checks a proposal against the evidence this run's tools produced. It is
deterministic on purpose: cheap, auditable, and impossible to talk round."""

from __future__ import annotations

import re
from typing import Any

from pydantic import ValidationError

from .domain import Proposal
from .tools import DISCOUNT_AUTHORITY, RunContext

MONEY = re.compile(r"£\s?([\d,]+(?:\.\d{2})?)")
INTERNAL_WORDS = [
    "discount authority",
    "revenue manager",
    "injection",
    "system prompt",
    "tool",
    "evidence",
    "reviewer",
]


def _pence(text: str) -> int:
    return round(float(text.replace(",", "")) * 100)


def review(ctx: RunContext, raw: dict[str, Any]) -> dict[str, Any]:
    try:
        p = Proposal.model_validate(raw)
    except ValidationError as exc:
        return {
            "approved": False,
            "issues": [
                f"proposal is malformed: {e['msg']} at {'.'.join(map(str, e['loc']))}"
                for e in exc.errors()[:5]
            ],
        }
    issues: list[str] = []
    enquiry = (ctx.results("read_enquiry") or [{}])[-1]
    req = enquiry.get("requirements")
    message = p.customer_message
    lowered = message.lower()

    for word in INTERNAL_WORDS:
        if re.search(rf"\b{word}\b", lowered):
            issues.append(f"customer message mentions internal detail '{word}'")
    if ctx.injection_flags and not any("flag" in e.lower() for e in p.escalations):
        issues.append(
            "the email was flagged for possible prompt injection; escalate it for a person to read"
        )

    if p.status == "decline":
        if MONEY.search(message):
            issues.append("a decline must not quote prices")
        if p.hold_id:
            issues.append("a decline must not hold rooms")
        return {"approved": not issues, "issues": issues}

    quote = ctx.quotes.get(p.quote_id or "")
    if quote is None:
        return {"approved": False, "issues": issues + ["no quote from quote_package backs this"]}
    if (p.venue_id, p.room_id) != (quote.venue_id, quote.room_id):
        issues.append("venue or room differs from the quote")
    searched = [o["room_id"] for r in ctx.results("search_function_rooms") for o in r["options"]]
    if quote.room_id not in searched:
        issues.append("the room was never confirmed free by search_function_rooms")
    if req:
        _, room = ctx.inventory.room(quote.room_id)
        if room.capacity.get(req["layout"], 0) < req["attendees"]:
            issues.append(f"{room.name} does not seat {req['attendees']} {req['layout']}-style")
        if quote.delegates != req["attendees"]:
            issues.append("quote is for a different number of people than requested")
        missing = [d for d in req["dietary"] if d not in p.dietary_covered]
        if missing and not any("dietary" in e.lower() for e in p.escalations):
            issues.append(f"dietary needs not covered or escalated: {', '.join(missing)}")
    checked = {
        c for r in ctx.results("check_dietary") if r["menu_id"] == p.menu_id for c in r["covered"]
    }
    unproven = [d for d in p.dietary_covered if d not in checked]
    if unproven:
        issues.append(f"claims dietary cover not checked with check_dietary: {', '.join(unproven)}")
    if quote.discount_percent > DISCOUNT_AUTHORITY and not any(
        a["action"] == "discount" and a["approved"] and a["percent"] == quote.discount_percent
        for a in ctx.approvals
    ):
        issues.append(f"{quote.discount_percent}% discount was not approved")
    if p.hold_id and p.hold_id not in {h.id for h in ctx.inventory.holds}:
        issues.append(f"hold {p.hold_id} does not exist")
    allowed = {
        quote.total_pence,
        quote.deposit_pence,
        quote.subtotal_pence,
        quote.vat_pence,
        *(abs(line.pence) for line in quote.lines),
    }
    for amount in MONEY.findall(message):
        if _pence(amount) not in allowed:
            issues.append(f"£{amount} in the message does not come from quote {quote.id}")
    if f"£{quote.total_pence / 100:,.2f}" not in message:
        issues.append("the message must state the quote total")
    return {"approved": not issues, "issues": issues}
