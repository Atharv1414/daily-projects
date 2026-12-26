"""What the agent can do. Every input is validated, and the rules live here and not in the prompt.

A tool returns text for the model and `facts` for the journal. The two are written together, so a
tool that only learns something needs no other protection. Tools that touch the outside world also
say how to find out, after a crash, whether they already did.
"""

from __future__ import annotations

import json
import re
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import date, timedelta
from enum import Enum
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from .errors import ToolRefused
from .estate import CaseState
from .office import Office

CHASE_AFTER_DAYS = 28
HMRC = "HM Revenue & Customs"


class Recovery(Enum):
    """How to settle whether an interrupted action happened."""

    LOCAL = "nothing left the building: run it again"
    SAME_KEY = "repeat it with the same key: the other side spots the repeat"
    LOOK_UP = "search the post book for our reference"
    ASK = "only a person can tell: ask"


@dataclass
class Context:
    state: CaseState
    office: Office
    key: str  # the same for every attempt at one tool call


@dataclass
class Outcome:
    text: str
    facts: list[dict[str, Any]] = field(default_factory=list)
    sleep_until: date | None = None
    question: str | None = None  # wait for this answer
    finished: bool = False


class Inputs(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class NoInputs(Inputs):
    pass


class WriteTo(Inputs):
    institution: str
    body: str = Field(min_length=20, max_length=2000)


class RecordValue(Inputs):
    code: str = Field(description="The holding's code, from the case file")
    pounds: int = Field(ge=0, le=100_000_000)
    letter_id: str = Field(description="The letter that states this figure")


class RaiseConcern(Inputs):
    letter_id: str
    reason: str = Field(min_length=5, max_length=300)


class HandOver(Inputs):
    reason: str = Field(min_length=5, max_length=300)


class AskApproval(Inputs):
    action: str = Field(pattern="^(pay_tax|submit_application)$")


class Wait(Inputs):
    days: int = Field(ge=1, le=60)


@dataclass(frozen=True)
class Tool:
    name: str
    description: str
    inputs: type[Inputs]
    run: Callable[[Context, Any], Outcome]
    # Decided per call, because an institution's channel decides it for letters.
    recovery: Callable[[Context, Any], Recovery] = lambda _c, _i: Recovery.LOCAL

    def schema(self) -> dict[str, Any]:
        shape = self.inputs.model_json_schema()
        shape.pop("title", None)
        return {"name": self.name, "description": self.description, "input_schema": shape}


def _status(ctx: Context, _: NoInputs) -> Outcome:
    unread = [m.id for m in ctx.office.letters() if m.id not in ctx.state.read_letters]
    return Outcome(json.dumps({**ctx.state.as_dict(ctx.office.today), "unread_letters": unread}))


def _read_letters(ctx: Context, _: NoInputs) -> Outcome:
    new = [m for m in ctx.office.letters() if m.id not in ctx.state.read_letters]
    letters = [
        {"id": m.id, "from": m.sender, "arrived": m.arrives.isoformat(), "text": m.text}
        for m in new
    ]
    return Outcome(
        json.dumps({"letters_from_outside": letters}),
        [{"fact": "read", "letter": m.id} for m in new],
    )


def _check_letter_may_go(ctx: Context, institution: str) -> None:
    if institution not in ctx.state.case.institutions:
        raise ToolRefused(
            f"{institution!r} is not in the case file. Known: {ctx.state.case.institutions}"
        )
    before = ctx.state.written.get(institution)
    if before:
        waited = (ctx.office.today - date.fromisoformat(before[-1])).days
        if waited < CHASE_AFTER_DAYS:
            left = CHASE_AFTER_DAYS - waited
            raise ToolRefused(f"We wrote {waited} days ago. Chase after {left} more days.")


def _write(ctx: Context, given: WriteTo) -> Outcome:
    _check_letter_may_go(ctx, given.institution)
    by_post = ctx.office.correspondents[given.institution].channel == "post"
    send = ctx.office.post if by_post else ctx.office.email
    receipt = send(given.institution, given.body, ctx.key)
    return _wrote(ctx, given, receipt)


def _wrote(ctx: Context, given: WriteTo, receipt: str) -> Outcome:
    fact = {"fact": "wrote", "to": given.institution, "day": ctx.office.today.isoformat()}
    return Outcome(f"Sent to {given.institution}, receipt {receipt}.", [fact])


def _letter_recovery(ctx: Context, given: WriteTo) -> Recovery:
    who = ctx.office.correspondents.get(given.institution)
    return Recovery.LOOK_UP if who and who.channel == "post" else Recovery.SAME_KEY


def _amounts(text: str) -> set[int]:
    return {int(m.replace(",", "")) for m in re.findall(r"£\s?(\d[\d,]*)", text)}


def _record_value(ctx: Context, given: RecordValue) -> Outcome:
    holding = ctx.state.case.holding(given.code)
    if holding is None:
        raise ToolRefused(f"No holding is called {given.code}.")
    if ctx.state.paid:
        raise ToolRefused("Tax is already paid on the old figures. Raise a concern instead.")
    letter = next((m for m in ctx.office.letters() if m.id == given.letter_id), None)
    if letter is None:
        raise ToolRefused(f"There is no letter {given.letter_id}.")
    if letter.sender != holding.institution:
        raise ToolRefused(f"{holding.code} is held by {holding.institution}, not {letter.sender}.")
    if given.pounds not in _amounts(letter.text):
        raise ToolRefused(f"Letter {letter.id} does not state £{given.pounds:,}.")
    fact = {"fact": "valued", "code": given.code, "pounds": given.pounds, "letter": letter.id}
    return Outcome(f"{given.code} recorded at £{given.pounds:,}.", [fact])


def _raise_concern(ctx: Context, given: RaiseConcern) -> Outcome:
    fact = {"fact": "concern", "letter": given.letter_id, "reason": given.reason}
    return Outcome("Noted for the solicitor.", [fact])


def _tax(ctx: Context, _: NoInputs) -> Outcome:
    tax = ctx.state.tax()
    if tax is None:
        raise ToolRefused(f"Still to value: {', '.join(ctx.state.missing)}.")
    return Outcome(json.dumps(tax.as_dict()))


def _ask_approval(ctx: Context, given: AskApproval) -> Outcome:
    tax = ctx.state.tax()
    if tax is None:
        raise ToolRefused(f"Still to value: {', '.join(ctx.state.missing)}.")
    now = ctx.state.approval_for(given.action)
    if now in ("waiting", "approved", "refused"):
        raise ToolRefused(f"Already asked about these figures. The answer: {now}.")
    question = {
        "kind": "approval",
        "action": given.action,
        "figures": tax.as_dict(),
        "concerns": ctx.state.concerns,
    }
    ctx.office.ask(ctx.key, question)
    return Outcome(
        "Asked. Work stops until the solicitor answers.",
        [{"fact": "asked", "id": ctx.key, "question": question}],
        question=ctx.key,
    )


def _need_approval(ctx: Context, action: str) -> None:
    status = ctx.state.approval_for(action)
    if status != "approved":
        raise ToolRefused(f"The solicitor's approval for {action} on these figures: {status}.")


def _pay_tax(ctx: Context, _: NoInputs) -> Outcome:
    _need_approval(ctx, "pay_tax")
    if ctx.state.paid:
        raise ToolRefused("The tax is already paid.")
    due = ctx.state.tax().due
    if due == 0:
        raise ToolRefused("No tax is due.")
    receipt = ctx.office.pay(HMRC, due)
    return _tax_paid(ctx, receipt)


def _tax_paid(ctx: Context, receipt: str) -> Outcome:
    due = ctx.state.tax().due
    return Outcome(
        f"Paid £{due:,} to {HMRC}, receipt {receipt}.",
        [{"fact": "paid", "to": HMRC, "pounds": due}],
    )


def _submit(ctx: Context, _: NoInputs) -> Outcome:
    _need_approval(ctx, "submit_application")
    if ctx.state.application:
        raise ToolRefused("The application is already in.")
    tax = ctx.state.tax()
    if tax.due and not ctx.state.paid:
        raise ToolRefused("The tax has to be paid before the application.")
    receipt = ctx.office.apply_for_probate(tax.as_dict(), ctx.key)
    return Outcome(f"Application {receipt} is in.", [{"fact": "applied", "receipt": receipt}])


def _wait(ctx: Context, given: Wait) -> Outcome:
    until = ctx.office.today + timedelta(days=given.days)
    return Outcome(f"Sleeping until {until} or the next letter.", sleep_until=until)


def _finish(ctx: Context, _: NoInputs) -> Outcome:
    if not ctx.state.application:
        raise ToolRefused("The case is not finished: no application has gone in.")
    return Outcome("Case closed.", finished=True)


def _hand_over(ctx: Context, given: HandOver) -> Outcome:
    fact = {"fact": "concern", "letter": "", "reason": given.reason}
    return Outcome("Handed to the solicitor.", [fact], finished=True)


TOOLS: dict[str, Tool] = {
    t.name: t
    for t in (
        Tool("case_status", "What is known, owed, approved and still to do.", NoInputs, _status),
        Tool("read_letters", "Open the letters that have arrived.", NoInputs, _read_letters),
        Tool(
            "write_to_institution",
            f"Write to an institution in the case file. Chasers wait {CHASE_AFTER_DAYS} days.",
            WriteTo,
            _write,
            _letter_recovery,
        ),
        Tool(
            "record_value",
            "Record a holding's value at the date of death. The letter must state the figure. "
            "Recording again replaces the old figure.",
            RecordValue,
            _record_value,
        ),
        Tool(
            "raise_concern", "Tell the solicitor about something odd.", RaiseConcern, _raise_concern
        ),
        Tool("calculate_tax", "Inheritance tax on the recorded values.", NoInputs, _tax),
        Tool(
            "ask_approval",
            "Ask the solicitor to approve paying the tax or applying, on the present figures.",
            AskApproval,
            _ask_approval,
            lambda _c, _i: Recovery.SAME_KEY,
        ),
        Tool(
            "pay_tax",
            "Pay the approved tax to HMRC.",
            NoInputs,
            _pay_tax,
            lambda _c, _i: Recovery.ASK,
        ),
        Tool(
            "submit_application",
            "Send the probate application.",
            NoInputs,
            _submit,
            lambda _c, _i: Recovery.SAME_KEY,
        ),
        Tool("wait", "Sleep for some days. A letter wakes you sooner.", Wait, _wait),
        Tool(
            "hand_over",
            "Stop and give the case to the solicitor, saying why.",
            HandOver,
            _hand_over,
        ),
        Tool("finish", "Close the case once the application is in.", NoInputs, _finish),
    )
}


def parse(name: str, raw: dict[str, Any]) -> tuple[Tool, Inputs]:
    tool = TOOLS.get(name)
    if tool is None:
        raise ToolRefused(f"There is no tool called {name!r}.")
    try:
        return tool, tool.inputs.model_validate(raw)
    except ValidationError as exc:
        problems = "; ".join(f"{'.'.join(map(str, e['loc']))}: {e['msg']}" for e in exc.errors())
        raise ToolRefused(f"Bad input for {name}. {problems}") from None


def already_done(ctx: Context, tool: Tool, given: Inputs, receipt: str) -> Outcome:
    """What the tool would have said, for an action found to have happened before a crash."""
    if isinstance(given, WriteTo):
        return _wrote(ctx, given, receipt)
    if tool.name == "pay_tax":
        return _tax_paid(ctx, receipt)
    raise AssertionError(f"{tool.name} is never looked up")
