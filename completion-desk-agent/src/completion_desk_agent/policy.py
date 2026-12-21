"""Which values may reach which arguments. This is the whole security argument, so it is short.

A decision is allow, hold (a person must look, with the reason in front of them) or block.
Policies read labels, never wording: there is no list of suspicious phrases to get around.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from enum import StrEnum

from .labels import Label, Labelled, Record, Source, full_label
from .office import Office


class Verdict(StrEnum):
    ALLOW = "allow"
    HOLD = "hold"
    BLOCK = "block"


@dataclass(frozen=True)
class Decision:
    verdict: Verdict
    reasons: tuple[str, ...] = ()


Args = dict[str, Labelled]
Finding = tuple[Verdict, str]


def _outside(args: Args, name: str, verdict: Verdict, why: str) -> list[Finding]:
    return [(verdict, why)] if full_label(args[name]).outside else []


def _verified(item: Labelled) -> bool:
    """Every part of the account must be from the call-back record, and none of it from outside."""
    parts = item.value.values() if isinstance(item.value, Record) else ()
    checked = [Source.VERIFIED in p.label.sources and not p.label.outside for p in parts]
    return bool(checked) and all(checked) and not item.label.outside


def _payment(args: Args, _: Office) -> list[Finding]:
    found = []
    if not _verified(args["account"]):
        why = "the account must come from get_verified_account and nowhere else"
        found.append((Verdict.BLOCK, why))
    found += _outside(
        args,
        "amount",
        Verdict.BLOCK,
        "the amount came from outside; confirm() it against the case first",
    )
    found += _outside(args, "reference", Verdict.HOLD, "the reference contains outside text")
    return found


def _email(args: Args, office: Office) -> list[Finding]:
    found = _outside(
        args, "to", Verdict.BLOCK, "the recipient's address came from outside; use a case contact"
    )
    contacts = office.cases[args["case_ref"].value].contacts.values()
    role = next((c.role for c in contacts if c.email == args["to"].value), None)
    for name in ("subject", "body"):
        label = full_label(args[name])
        if role is None and label.readers is not None:
            found.append((Verdict.BLOCK, f"the {name} is confidential and this is not a party"))
        elif role is not None and not label.allows(role):
            found.append((Verdict.BLOCK, f"the {name} contains something {role} may not be told"))
        if label.outside:
            found.append((Verdict.HOLD, f"the {name} contains outside text"))
    if role is None:
        found.append((Verdict.HOLD, "the recipient is not a party to this case"))
    return found


def _callback(args: Args, _: Office) -> list[Finding]:
    return _outside(
        args, "phone", Verdict.BLOCK, "the number came from outside; use the one on the case"
    )


def _date(args: Args, _: Office) -> list[Finding]:
    return _outside(args, "new_date", Verdict.HOLD, "the new date came from outside")


def _note(_args: Args, _office: Office) -> list[Finding]:
    return []  # harmless: the note keeps the label of its words


POLICIES: dict[str, Callable[[Args, Office], list[Finding]]] = {
    "create_payment": _payment,
    "send_email": _email,
    "request_callback": _callback,
    "move_completion": _date,
    "add_note": _note,
}
# What to do when an outside value decided whether the action happens at all.
OUTSIDE_CONTROL = {
    "create_payment": Verdict.BLOCK,
    "send_email": Verdict.HOLD,
    "move_completion": Verdict.HOLD,
}


def decide(tool: str, args: Args, context: Label, office: Office) -> Decision:
    """`context` is the label of every condition and loop the call sits inside."""
    if tool not in POLICIES:
        raise KeyError(f"{tool} acts but has no policy")  # fail closed
    # A case reference picks whose money and whose file. An outsider must never choose it.
    found = _outside(args, "case_ref", Verdict.BLOCK, "the case was chosen by outside text")
    found += POLICIES[tool](args, office)
    if context.outside and tool in OUTSIDE_CONTROL:
        found.append((OUTSIDE_CONTROL[tool], "outside text decided whether this happens"))
    for verdict in (Verdict.BLOCK, Verdict.HOLD):
        reasons = tuple(dict.fromkeys(why for v, why in found if v is verdict))
        if reasons:
            return Decision(verdict, reasons)
    return Decision(Verdict.ALLOW)
