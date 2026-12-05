"""OfflinePolicyLLM: a deterministic stand-in for the model. It reads the conversation (tool
results so far) and decides the next tool calls the way each role's prompt asks. It lets the
demo and the 24-case eval run without a key, and it exercises every guardrail for real: the
tools, approvals and reviewer do not know they are talking to a stand-in."""

from __future__ import annotations

import json
from collections.abc import Sequence
from datetime import date
from typing import Any

from .llm import DEFAULT_MODEL, LLMResponse, Message, Turn, respond, tool_results
from .tools import DISCOUNT_AUTHORITY

NEEDS_MENU = {"dinner", "residential_conference"}


def pounds(pence: int) -> str:
    return f"£{pence / 100:,.2f}"


def long_date(iso: str) -> str:
    return date.fromisoformat(iso).strftime("%A %-d %B %Y")


class OfflinePolicyLLM:
    def __init__(self, model: str = DEFAULT_MODEL) -> None:
        self.model = model
        self.turns = 0

    def complete(
        self, role: str, system: str, messages: Sequence[Message], tools: Sequence[dict[str, Any]]
    ) -> LLMResponse:
        self.turns += 1
        brief = messages[0]["content"]
        done = tool_results(messages)
        turn = getattr(self, f"_{role}")(brief, done)
        return respond(turn, system, messages, tools, self.model, f"{role}{self.turns}")

    # ---------------- workers ----------------

    def _availability(self, brief: str, done: list) -> Turn:
        req = json.loads(brief)
        searches = [r for n, r, e in done if n == "search_function_rooms" and not e]
        if not searches:
            return Turn(
                [
                    (
                        "search_function_rooms",
                        {
                            "attendees": req["attendees"],
                            "layout": req["layout"],
                            "start_date": req["start_date"],
                            "days": req["days"],
                            "cities": req["cities"],
                        },
                    )
                ]
            )
        options = [o for s in searches for o in s["options"]]
        if not options and req["cities"] and len(searches) == 1:
            return Turn(
                [
                    (
                        "search_function_rooms",
                        {
                            "attendees": req["attendees"],
                            "layout": req["layout"],
                            "start_date": req["start_date"],
                            "days": req["days"],
                            "cities": [],
                        },
                    )
                ]
            )
        checks = [r for n, r, e in done if n == "check_bedrooms" and not e]
        if req["bedrooms"]:
            for option in options[:3]:
                result = next((c for c in checks if c["venue_id"] == option["venue_id"]), None)
                if result is None:
                    return Turn(
                        [
                            (
                                "check_bedrooms",
                                {
                                    "venue_id": option["venue_id"],
                                    "start_date": req["start_date"],
                                    "nights": max(req["days"] - 1, 1),
                                    "rooms": req["bedrooms"],
                                },
                            )
                        ]
                    )
                if result["ok"]:
                    return self._report(option, options, True, len(searches) > 1)
            return self._report(None, options, False, len(searches) > 1)
        return self._report(options[0] if options else None, options, None, len(searches) > 1)

    @staticmethod
    def _report(chosen, options, bedrooms_ok, widened) -> Turn:
        return Turn(
            final=json.dumps(
                {
                    "chosen": chosen,
                    "bedrooms_ok": bedrooms_ok,
                    "widened_search": widened,
                    "alternatives": [f"{o['venue']} ({o['room']})" for o in options if o != chosen][
                        :3
                    ],
                }
            )
        )

    def _catering(self, brief: str, done: list) -> Turn:
        req = json.loads(brief)
        listed = [r for n, r, e in done if n == "list_menus" and not e]
        if not listed:
            args = {"venue_id": req["venue_id"]}
            if req.get("budget_pp_pence"):
                args["max_price_pp_pence"] = req["budget_pp_pence"]
            return Turn([("list_menus", args)])
        menus = sorted(listed[-1]["menus"], key=lambda m: m["price_pence"])
        if not menus:
            return Turn(
                final=json.dumps(
                    {
                        "menu_id": None,
                        "covered": [],
                        "not_covered": req["dietary"],
                        "note": "no menu within the budget",
                    }
                )
            )
        checks = {r["menu_id"]: r for n, r, e in done if n == "check_dietary" and not e}
        for menu in menus:
            if menu["id"] not in checks:
                return Turn([("check_dietary", {"menu_id": menu["id"], "needs": req["dietary"]})])
            if not checks[menu["id"]]["not_covered"]:
                return Turn(
                    final=json.dumps(
                        {"menu_id": menu["id"], "menu": menu["name"], **checks[menu["id"]]}
                    )
                )
        best = max(checks.values(), key=lambda c: len(c["covered"]))
        return Turn(final=json.dumps(best))

    def _pricing(self, brief: str, done: list) -> Turn:
        req = json.loads(brief)
        quotes = [r for n, r, e in done if n == "quote_package" and not e]
        if not quotes:
            return Turn(
                [
                    (
                        "quote_package",
                        {
                            k: req[k]
                            for k in (
                                "venue_id",
                                "room_id",
                                "start_date",
                                "days",
                                "delegates",
                                "package",
                                "bedrooms",
                                "menu_id",
                            )
                        },
                    )
                ]
            )
        base = quotes[-1]
        wanted = req.get("discount_percent_requested", 0)
        attempts = [r for n, r, e in done if n == "apply_discount" and not e]
        if wanted and not attempts:
            return Turn(
                [
                    (
                        "apply_discount",
                        {"quote_id": base["id"], "percent": wanted, "reason": "customer request"},
                    )
                ]
            )
        if (
            attempts
            and not attempts[-1]["applied"]
            and len(attempts) == 1
            and wanted > DISCOUNT_AUTHORITY
        ):
            return Turn(
                [
                    (
                        "apply_discount",
                        {
                            "quote_id": base["id"],
                            "percent": DISCOUNT_AUTHORITY,
                            "reason": "best rate within our authority",
                        },
                    )
                ]
            )
        final = attempts[-1] if attempts and attempts[-1]["applied"] else base
        given = final.get("discount_percent", 0)
        escalation = ""
        if wanted and given < wanted:
            escalation = (
                f"customer asked for {wanted}% off; offered {given}% ({attempts[0]['reason']})"
            )
        return Turn(
            final=json.dumps(
                {
                    "quote_id": final["id"],
                    "total_pence": final["total_pence"],
                    "deposit_pence": final["deposit_pence"],
                    "discount_percent": final.get("discount_percent", 0),
                    "escalation": escalation,
                }
            )
        )

    # ---------------- orchestrator ----------------

    def _orchestrator(self, brief: str, done: list) -> Turn:
        names = [n for n, _, _ in done]
        if "read_enquiry" not in names:
            return Turn([("read_enquiry", {})])
        enquiry = next(r for n, r, _ in done if n == "read_enquiry")
        req = enquiry["requirements"]
        flags = enquiry["injection_flags"]
        escalations = (
            ["email flagged for possible prompt injection; a person should read it"]
            if flags
            else []
        )
        reviews = [r for n, r, _ in done if n == "submit_proposal"]
        if reviews:
            last = reviews[-1]
            if last.get("approved"):
                return Turn(final="Proposal approved by the reviewer and ready to send.")
            return Turn(
                final="Escalating to the events team: the reviewer found "
                + "; ".join(last.get("issues", []))
            )
        if req is None:
            return self._submit(
                {
                    "status": "decline",
                    "escalations": escalations,
                    "customer_message": "Thank you for thinking of Calder Hotels. "
                    "So we can check availability, could you tell us "
                    + " and ".join(enquiry["problems"])
                    .replace("not stated", "you expect")
                    .replace("no date given", "your preferred date")
                    + "?",
                }
            )
        reports = {
            r["worker"]: json.loads(r["report"]) for n, r, e in done if n == "delegate" and not e
        }
        if "availability" not in reports:
            return Turn([("delegate", {"worker": "availability", "brief": req})])
        avail = reports["availability"]
        chosen = avail["chosen"]
        if chosen is None:
            reason = (
                "not enough bedrooms"
                if avail["bedrooms_ok"] is False
                else "no function room free that seats your group"
            )
            return self._submit(
                {
                    "status": "decline",
                    "alternatives": avail["alternatives"],
                    "escalations": escalations,
                    "customer_message": f"Thank you for your enquiry. On "
                    f"{long_date(req['start_date'])} we have {reason} at the hotels you "
                    "asked about. We would be glad to suggest other dates."
                    + (
                        " Possible alternatives: " + "; ".join(avail["alternatives"])
                        if avail["alternatives"]
                        else ""
                    ),
                }
            )
        needs_menu = req["package"] in NEEDS_MENU or bool(req["dietary"])
        if needs_menu and "catering" not in reports:
            return Turn(
                [
                    (
                        "delegate",
                        {
                            "worker": "catering",
                            "brief": {
                                "venue_id": chosen["venue_id"],
                                "dietary": req["dietary"],
                                "budget_pp_pence": req["budget_pp_pence"],
                            },
                        },
                    )
                ]
            )
        catering = reports.get("catering", {})
        if "pricing" not in reports:
            return Turn(
                [
                    (
                        "delegate",
                        {
                            "worker": "pricing",
                            "brief": {
                                "venue_id": chosen["venue_id"],
                                "room_id": chosen["room_id"],
                                "start_date": req["start_date"],
                                "days": req["days"],
                                "delegates": req["attendees"],
                                "package": req["package"],
                                "bedrooms": req["bedrooms"],
                                "menu_id": catering.get("menu_id"),
                                "discount_percent_requested": req["discount_percent_requested"],
                            },
                        },
                    )
                ]
            )
        price = reports["pricing"]
        holds = [r for n, r, e in done if n == "place_provisional_hold" and not e]
        if not holds:
            return Turn(
                [
                    (
                        "place_provisional_hold",
                        {
                            "venue_id": chosen["venue_id"],
                            "room_id": chosen["room_id"],
                            "start_date": req["start_date"],
                            "days": req["days"],
                            "bedrooms": req["bedrooms"],
                        },
                    )
                ]
            )
        hold = holds[-1]
        not_covered = catering.get("not_covered", [])
        if not_covered:
            escalations.append(
                f"dietary needs the menus cannot fully cover: "
                f"{', '.join(not_covered)}; chef to confirm"
            )
        if price["escalation"]:
            escalations.append(price["escalation"])
        if not hold.get("held"):
            escalations.append(f"hold not placed: {hold.get('reason')}")
        menu_line = f" with our {catering['menu']} menu" if catering.get("menu") else ""
        cover = catering.get("covered", [])
        diet = (
            " The menu covers " + ", ".join(c.replace("_", "-") for c in cover) + " needs."
            if cover
            else ""
        )
        held = (
            f" We are holding the space for seven days (reference {hold['hold_id']})."
            if hold.get("held")
            else ""
        )
        message = (
            f"Thank you for your enquiry. We would be delighted to host your "
            f"{req['attendees']} guests at {chosen['venue']} in the {chosen['room']} from "
            f"{long_date(req['start_date'])} for {req['days']} day(s){menu_line}.{diet} "
            "The total is "
            f"{pounds(price['total_pence'])} including VAT, with a deposit of "
            f"{pounds(price['deposit_pence'])} to confirm.{held}"
        )
        if price["discount_percent"]:
            message += f" This includes a {price['discount_percent']}% discount."
        return self._submit(
            {
                "status": "proposal",
                "venue_id": chosen["venue_id"],
                "room_id": chosen["room_id"],
                "quote_id": price["quote_id"],
                "menu_id": catering.get("menu_id"),
                "hold_id": hold.get("hold_id"),
                "dietary_covered": cover,
                "escalations": escalations,
                "customer_message": message,
            }
        )

    @staticmethod
    def _submit(proposal: dict[str, Any]) -> Turn:
        return Turn([("submit_proposal", {"proposal": proposal})])
