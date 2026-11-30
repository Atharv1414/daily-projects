"""The policy engine: checks a request against every rule in the client's plan.

A request is admitted only if *all* rules allow it, and allowance is consumed from all
rules or from none. Without that all-or-nothing step, a request blocked by the daily cap
would still burn a burst token, and a client hammering a blocked endpoint would lock
itself out of the other rules too.
"""

from __future__ import annotations

from dataclasses import dataclass

from .algorithms import Decision
from .config import Plan, Rule
from .storage import Store


@dataclass(frozen=True)
class RuleResult:
    rule: Rule
    decision: Decision


@dataclass(frozen=True)
class Verdict:
    """Combined result across all of a plan's rules."""

    allowed: bool
    results: tuple[RuleResult, ...]

    @property
    def binding(self) -> RuleResult:
        """The rule that decided the outcome.

        If denied: the blocking rule with the longest wait (waiting that long satisfies the
        others too). If allowed: the rule with the least allowance left.
        """
        if not self.allowed:
            blocked = [r for r in self.results if not r.decision.allowed]
            return max(blocked, key=lambda r: r.decision.retry_after)
        return min(self.results, key=lambda r: (r.decision.remaining, -r.decision.reset_after))

    @property
    def retry_after(self) -> float:
        return 0.0 if self.allowed else self.binding.decision.retry_after


class RateLimiter:
    """Applies :class:`~api_rate_limiter.config.Plan` rules using a shared :class:`Store`."""

    def __init__(self, store: Store) -> None:
        self.store = store

    @staticmethod
    def state_key(client_id: str, plan: Plan, rule: Rule) -> str:
        # The plan is part of the key so an upgrade starts the client on fresh counters.
        return f"{client_id}:{plan.name}:{rule.name}"

    def check(self, client_id: str, plan: Plan, now: float, cost: int = 1) -> Verdict:
        """Decide a request and, if admitted, consume ``cost`` from every rule atomically."""
        with self.store.transaction() as tx:
            pending = []
            for rule in plan.rules:
                key = self.state_key(client_id, plan, rule)
                decision, new_state = rule.algorithm.evaluate(tx.get(key), now, cost)
                pending.append((key, rule, decision, new_state))
            allowed = all(d.allowed for _, _, d, _ in pending)
            if allowed and cost > 0:
                for key, rule, decision, new_state in pending:
                    expires = now + max(decision.reset_after, rule.algorithm.window)
                    tx.put(key, new_state, expires)
        results = tuple(RuleResult(rule, decision) for _, rule, decision, _ in pending)
        return Verdict(allowed, results)

    def peek(self, client_id: str, plan: Plan, now: float) -> Verdict:
        """Current allowance for every rule, without consuming anything."""
        return self.check(client_id, plan, now, cost=0)
