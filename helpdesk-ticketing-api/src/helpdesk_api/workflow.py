"""The ticket lifecycle as an explicit state machine.

::

    new ──assign──▶ open ◀──customer replies── pending_customer
                     │  └──────wait on customer──────▲
                     ▼                               │
                  resolved ──confirm / 5 days──▶ closed
                     │
                     └──reopen (requester, within 5 business days)──▶ open
"""

from __future__ import annotations

ACTIVE_STATUSES = frozenset({"new", "open", "pending_customer"})
STATUSES = ("new", "open", "pending_customer", "resolved", "closed")

TRANSITIONS: dict[str, frozenset[str]] = {
    "new": frozenset({"open"}),
    "open": frozenset({"pending_customer", "resolved"}),
    "pending_customer": frozenset({"open", "resolved"}),
    "resolved": frozenset({"open", "closed"}),
    "closed": frozenset(),
}

#: Transitions a requester may make on their own ticket: reopen or confirm a fix.
REQUESTER_TRANSITIONS = frozenset({("resolved", "open"), ("resolved", "closed")})

#: How long after resolution a requester may still reopen, and when resolved tickets auto-close.
REOPEN_WINDOW_BUSINESS_DAYS = 5


def can_transition(current: str, target: str) -> bool:
    """Whether the state machine allows ``current`` to move to ``target``."""
    return target in TRANSITIONS.get(current, frozenset())


def requester_may(current: str, target: str) -> bool:
    """Whether a requester (not an agent) may make this transition."""
    return (current, target) in REQUESTER_TRANSITIONS
