"""The things a grant-funded charity actually has to keep track of.

Restricted funding is the whole difficulty. A grant does not give the charity money;
it gives the charity permission to spend money on particular costs, within a window,
subject to caps. Anything not claimed by the deadline goes back to the funder, and
anything not covered by a grant comes out of unrestricted reserves.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from enum import StrEnum


class CostCategory(StrEnum):
    STAFF = "staff"
    SESSIONS = "sessions"
    TRAINING = "training"
    TRAVEL = "travel"
    PREMISES = "premises"
    EQUIPMENT = "equipment"
    OVERHEADS = "overheads"


class BidOutcome(StrEnum):
    WON = "won"
    LOST = "lost"
    WITHDRAWN = "withdrawn"


@dataclass(frozen=True)
class Funder:
    id: str
    name: str
    kind: str  # trust, lottery, local authority, corporate, individual
    typical_award: float
    overhead_cap: float  # share of an award that may go on overheads
    decision_weeks: int


@dataclass(frozen=True)
class Bid:
    id: str
    funder_id: str
    theme: str
    submitted: date
    requested: float
    officer_days: float
    outcome: BidOutcome
    awarded: float
    relationship_years: float
    prior_awards: int
    match_funding: bool
    co_designed_with_funder: bool
    deadline_days_spare: int

    @property
    def won(self) -> bool:
        return self.outcome is BidOutcome.WON


@dataclass(frozen=True)
class Grant:
    """An award, with the strings attached."""

    id: str
    funder_id: str
    bid_id: str
    awarded: float
    starts: date
    ends: date
    eligible_categories: frozenset[CostCategory]
    overhead_cap: float
    max_monthly_claim: float | None = None

    def covers(self, when: date, category: CostCategory) -> bool:
        return self.starts <= when <= self.ends and category in self.eligible_categories

    @property
    def overhead_allowance(self) -> float:
        return round(self.awarded * self.overhead_cap, 2)


@dataclass(frozen=True)
class CostLine:
    """One month of one kind of cost on one project."""

    id: str
    project: str
    month: date
    category: CostCategory
    amount: float


@dataclass
class AllocationResult:
    """What a strategy managed to claim, and what it left on the table."""

    strategy: str
    allocations: dict[tuple[str, str], float] = field(default_factory=dict)  # (cost, grant) -> £
    claimed_by_grant: dict[str, float] = field(default_factory=dict)
    unclaimed_costs: float = 0.0  # falls on unrestricted reserves
    expired_funding: float = 0.0  # handed back to funders unspent
    runtime_seconds: float = 0.0

    @property
    def total_claimed(self) -> float:
        return round(sum(self.claimed_by_grant.values()), 2)

    def claimed_for(self, grant_id: str) -> float:
        return round(self.claimed_by_grant.get(grant_id, 0.0), 2)
