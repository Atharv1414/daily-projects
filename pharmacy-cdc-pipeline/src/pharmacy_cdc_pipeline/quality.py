"""Data-quality rules checked on every change event.

Replication must stay faithful, so a failing row is still applied: the issue is recorded in
``dq_issues`` for someone to fix at source. Only events the warehouse cannot represent at all
(unknown columns, halted tables) are quarantined instead.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable

from .model import ChangeEvent, Op
from .workload import is_valid_nhs_number

# Allowed prescription status moves. Anything else means the PMR system has a bug.
STATUS_FLOW = {
    ("received", "dispensed"),
    ("received", "cancelled"),
    ("dispensed", "collected"),
}

Rule = Callable[[ChangeEvent], str | None]


def _nhs_number(e: ChangeEvent) -> str | None:
    if e.table == "patient" and e.after is not None:
        value = e.after.get("nhs_number")
        if not is_valid_nhs_number(value):
            return f"NHS number {value!r} fails the Modulus 11 check"
    return None


def _quantity(e: ChangeEvent) -> str | None:
    if e.table == "rx_item" and e.after is not None:
        quantity, owing = e.after.get("quantity"), e.after.get("owing")
        if quantity is None or quantity <= 0:
            return f"quantity {quantity} is not positive"
        if owing is not None and not 0 <= owing <= quantity:
            return f"owing {owing} outside 0..{quantity}"
    return None


def _status_flow(e: ChangeEvent) -> str | None:
    if e.table == "prescription" and e.op is Op.UPDATE and e.before and e.after:
        move = (e.before.get("status"), e.after.get("status"))
        if move[0] != move[1] and move not in STATUS_FLOW:
            return f"status moved {move[0]} -> {move[1]}"
    return None


def _negative_stock(e: ChangeEvent) -> str | None:
    if e.table == "stock" and e.after is not None and (e.after.get("on_hand") or 0) < 0:
        return f"on_hand is {e.after['on_hand']}"
    return None


RULES: dict[str, Rule] = {
    "valid_nhs_number": _nhs_number,
    "positive_quantity": _quantity,
    "status_flow": _status_flow,
    "non_negative_stock": _negative_stock,
}


def check(events: Iterable[ChangeEvent]) -> list[tuple[ChangeEvent, str, str]]:
    """Returns (event, rule, detail) for every rule an event breaks."""
    issues: list[tuple[ChangeEvent, str, str]] = []
    for e in events:
        if e.op not in (Op.INSERT, Op.UPDATE, Op.READ):
            continue
        for name, rule in RULES.items():
            detail = rule(e)
            if detail is not None:
                issues.append((e, name, detail))
    return issues
