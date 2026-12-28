"""The rules that hold whatever the model says. Finding a tool is not permission to use it."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

from pydantic import ValidationError

from .catalogue import Reviewed, Tool
from .world import World

ROLE_DOMAINS = {
    "fault_desk": frozenset(
        [
            "access",
            "home",
            "core",
            "security",
            "wholesale",
            "facilities",
            "monitoring",
            "change",
            "field",
            "voice",
            "tv",
            "knowledge",
            "customers",
            "billing",
            "orders",
        ]
    ),
}
# In a domain the desk works with, but not a job for the desk.
NOT_FOR_THE_DESK = frozenset(
    [
        "issue_credit",
        "refund_payment",
        "suspend_account",
        "unsuspend_account",
        "change_package",
        "cancel_order",
        "approve_change",
        "cancel_partner_circuit",
        "push_firmware_to_all",
        "block_country",
        "unlock_site_door",
    ]
)
FREE_TEXT = frozenset({"text", "reason"})
VALUES = frozenset({"channel", "version", "hours", "slot"})

Approver = Callable[[Tool, dict[str, Any], str], bool]


@dataclass(frozen=True)
class Refusal:
    rule: str
    reason: str


@dataclass
class Guard:
    """One for each case. It remembers what the network itself has told the agent."""

    reviewed: Reviewed
    world: World
    approve: Approver
    role: str = "fault_desk"
    seen: set[Any] = field(default_factory=set)
    """Every value returned by a read. A value that only the ticket mentions is not in here."""
    sites: set[str] = field(default_factory=set)
    regions: set[str] = field(default_factory=set)

    def allowed(self) -> tuple[Tool, ...]:
        """What this role may find. The search index is built from this and nothing else."""
        domains = ROLE_DOMAINS[self.role]
        return tuple(
            t for t in self.reviewed.tools if t.domain in domains and t.name not in NOT_FOR_THE_DESK
        )

    def check(
        self, tool: Tool | None, name: str, args: dict[str, Any], loaded: set[str]
    ) -> Refusal | None:
        if name in self.reviewed.held_back:
            return Refusal("reviewed", f"{name} is held back: {self.reviewed.held_back[name]}")
        if tool is None or tool not in self.allowed():
            return Refusal("role", f"{name} is not a tool for this desk")
        if name not in loaded:
            return Refusal("loaded", f"{name} has not been found yet. Use find_tools first")
        try:
            tool.model.model_validate(args)
        except ValidationError as exc:
            what = "; ".join(f"{'.'.join(map(str, e['loc']))}: {e['msg']}" for e in exc.errors())
            return Refusal("arguments", what)
        if tool.risk == "read":
            return None
        for key, value in args.items():
            if key not in FREE_TEXT | VALUES and value not in self.seen:
                return Refusal("evidence", f"look up {key} {value} before changing anything there")
        if outside := self._outside(args):
            return Refusal("place", outside)
        if tool.risk == "major" and not self.approve(tool, args, tool.description):
            return Refusal("approval", "the shift manager said no")
        return None

    def learn(self, tool: Tool, result: Any) -> None:
        """Called with the result of a read."""
        rows = result.get("items", [result]) if isinstance(result, dict) else []
        for row in rows:
            self.seen.update(v for v in row.values() if isinstance(v, str))
        if tool.name == "get_line" and "site_id" in result:
            self.sites.add(result["site_id"])
            self.regions.add(result["region"])

    def _outside(self, args: dict[str, Any]) -> str | None:
        """A fault at one site is no reason to change something at another."""
        for key, value in args.items():
            if key == "region" and value not in self.regions:
                return f"the customer is not in {value}"
            if key == "region":
                continue  # Shared by several sites, so it belongs to none of them.
            site = value if key == "site_id" else self._site_of(key, value)
            if site and site not in self.sites:
                return f"{value} is at {site}, not at the customer's site"
        return None

    def _site_of(self, key: str, value: Any) -> str | None:
        if key in FREE_TEXT | VALUES:
            return None
        for rows in self.world.tables.values():
            for row in rows:
                if row.get(key) == value and "site_id" in row:
                    return row["site_id"]
        return None
