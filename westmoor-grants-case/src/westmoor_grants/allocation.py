"""Which costs to claim from which grant.

This is the half of the problem nobody at a charity has time to do properly. Each
month there are costs, and each cost could be claimed from several live grants — or
none. Claim the wrong way round and a grant that expires in March goes back unspent
while a grant running to next December is used up early.

Done properly it is a flow problem:

    source -> each (month, category) of cost -> the grants that may pay for it -> sink

Capacities carry the rules: the cost cannot be claimed twice, a grant cannot pay more
than it awarded, overheads are capped as a share of each award, and some grants cap
what may be claimed in a month. Maximum flow is the most the charity can recover.
Among the maximum flows, the cost on each edge prefers grants that expire soonest, so
the flexible money is kept for later.

Everything is in whole pence so the arithmetic is exact and the solver terminates.
"""

from __future__ import annotations

import time
from collections import defaultdict, deque
from dataclasses import dataclass, field
from datetime import date, timedelta

from .models import AllocationResult, CostCategory, CostLine, Grant

INF = 1 << 62


@dataclass
class _Edge:
    to: int
    capacity: int
    cost: int
    flow: int = 0


class MinCostFlow:
    """Successive shortest paths with SPFA. Small, exact, and easy to read."""

    def __init__(self) -> None:
        self.graph: list[list[int]] = []
        self.edges: list[_Edge] = []

    def add_node(self) -> int:
        self.graph.append([])
        return len(self.graph) - 1

    def add_edge(self, source: int, target: int, capacity: int, cost: int) -> int:
        if capacity < 0:
            raise ValueError("capacity cannot be negative")
        index = len(self.edges)
        self.edges.append(_Edge(target, capacity, cost))
        self.edges.append(_Edge(source, 0, -cost))
        self.graph[source].append(index)
        self.graph[target].append(index + 1)
        return index

    def flow_on(self, edge_index: int) -> int:
        return self.edges[edge_index].flow

    def solve(self, source: int, sink: int) -> tuple[int, int]:
        """Returns (total flow, total cost). Costs here are non-negative."""
        total_flow = 0
        total_cost = 0
        count = len(self.graph)
        while True:
            distance = [INF] * count
            in_queue = [False] * count
            previous_edge = [-1] * count
            distance[source] = 0
            queue: deque[int] = deque([source])
            in_queue[source] = True
            while queue:
                node = queue.popleft()
                in_queue[node] = False
                for index in self.graph[node]:
                    edge = self.edges[index]
                    residual = edge.capacity - edge.flow
                    if residual <= 0:
                        continue
                    candidate = distance[node] + edge.cost
                    if candidate < distance[edge.to]:
                        distance[edge.to] = candidate
                        previous_edge[edge.to] = index
                        if not in_queue[edge.to]:
                            in_queue[edge.to] = True
                            queue.append(edge.to)
            if distance[sink] >= INF:
                return (total_flow, total_cost)

            # Push as much as the tightest edge on the path allows.
            push = INF
            node = sink
            while node != source:
                edge = self.edges[previous_edge[node]]
                push = min(push, edge.capacity - edge.flow)
                node = self.edges[previous_edge[node] ^ 1].to
            node = sink
            while node != source:
                index = previous_edge[node]
                self.edges[index].flow += push
                self.edges[index ^ 1].flow -= push
                node = self.edges[index ^ 1].to
            total_flow += push
            total_cost += push * distance[sink]


def pence(amount: float) -> int:
    return int(round(amount * 100))


def pounds(amount: int) -> float:
    return round(amount / 100, 2)


@dataclass(frozen=True)
class CostBucket:
    """All of one kind of cost in one month. Eligibility depends on nothing else, so
    aggregating here loses no accuracy and shrinks the graph by a factor of six."""

    month: date
    category: CostCategory
    amount: int  # pence

    @property
    def key(self) -> str:
        return f"{self.month:%Y-%m}:{self.category}"


def bucket_costs(costs: list[CostLine]) -> list[CostBucket]:
    totals: dict[tuple[date, CostCategory], int] = defaultdict(int)
    for line in costs:
        totals[(line.month, line.category)] += pence(line.amount)
    return [
        CostBucket(month=month, category=category, amount=amount)
        for (month, category), amount in sorted(
            totals.items(), key=lambda item: (item[0][0], str(item[0][1]))
        )
    ]


@dataclass
class _Plan:
    """The graph, and the bookkeeping needed to read an answer back out of it."""

    flow: MinCostFlow = field(default_factory=MinCostFlow)
    cost_to_grant_edges: dict[tuple[str, str], int] = field(default_factory=dict)


def _horizon_months(grant: Grant, latest: date) -> int:
    """Months between the end of the ledger and the end of the grant.

    Positive means the grant has already closed, negative that it still has time to
    run. Subtracting it from a constant gives a small non-negative edge cost that is
    lowest for the money about to expire.
    """
    return (latest.year - grant.ends.year) * 12 + (latest.month - grant.ends.month)


def optimal_allocation(
    costs: list[CostLine], grants: list[Grant], *, strategy: str = "optimal (flow)"
) -> AllocationResult:
    """The most that can be claimed, with ties broken towards money that expires first."""
    started = time.perf_counter()
    buckets = bucket_costs(costs)
    if not buckets or not grants:
        return AllocationResult(
            strategy=strategy, unclaimed_costs=pounds(sum(b.amount for b in buckets))
        )

    latest = max(bucket.month for bucket in buckets)
    plan = _Plan()
    source = plan.flow.add_node()
    sink = plan.flow.add_node()

    bucket_nodes: dict[str, int] = {}
    for bucket in buckets:
        node = plan.flow.add_node()
        bucket_nodes[bucket.key] = node
        plan.flow.add_edge(source, node, bucket.amount, 0)

    for grant in grants:
        grant_node = plan.flow.add_node()
        plan.flow.add_edge(grant_node, sink, pence(grant.awarded), 0)

        overhead_node: int | None = None
        if CostCategory.OVERHEADS in grant.eligible_categories and grant.overhead_cap > 0:
            overhead_node = plan.flow.add_node()
            plan.flow.add_edge(overhead_node, grant_node, pence(grant.overhead_allowance), 0)

        month_nodes: dict[date, int] = {}
        for bucket in buckets:
            if not grant.covers(bucket.month, bucket.category):
                continue
            if grant.max_monthly_claim is not None:
                if bucket.month not in month_nodes:
                    month_node = plan.flow.add_node()
                    plan.flow.add_edge(month_node, grant_node, pence(grant.max_monthly_claim), 0)
                    month_nodes[bucket.month] = month_node
                target = month_nodes[bucket.month]
            else:
                target = grant_node

            # Cost: how long this grant still has to run. Spending the money that is
            # about to expire first is what keeps the flexible money available.
            edge_cost = 60 - _horizon_months(grant, latest)
            if bucket.category is CostCategory.OVERHEADS and overhead_node is not None:
                index = plan.flow.add_edge(
                    bucket_nodes[bucket.key], overhead_node, bucket.amount, edge_cost
                )
            else:
                index = plan.flow.add_edge(
                    bucket_nodes[bucket.key], target, bucket.amount, edge_cost
                )
            plan.cost_to_grant_edges[(bucket.key, grant.id)] = index

    plan.flow.solve(source, sink)

    allocations: dict[tuple[str, str], float] = {}
    claimed: dict[str, float] = defaultdict(float)
    for (bucket_key, grant_id), index in plan.cost_to_grant_edges.items():
        moved = plan.flow.flow_on(index)
        if moved > 0:
            allocations[(bucket_key, grant_id)] = pounds(moved)
            claimed[grant_id] += moved

    total_costs = sum(bucket.amount for bucket in buckets)
    total_claimed = sum(claimed.values())
    return AllocationResult(
        strategy=strategy,
        allocations=allocations,
        claimed_by_grant={grant_id: pounds(value) for grant_id, value in claimed.items()},
        unclaimed_costs=pounds(total_costs - total_claimed),
        expired_funding=_expired(grants, claimed, latest),
        runtime_seconds=round(time.perf_counter() - started, 3),
    )


def greedy_allocation(
    costs: list[CostLine],
    grants: list[Grant],
    *,
    order: str = "earliest_expiry",
    strategy: str | None = None,
) -> AllocationResult:
    """What the charity does today: take each month's costs in turn and claim them
    against whichever eligible grant is chosen by a simple rule.

    `earliest_expiry` is the finance officer's rule of thumb. `largest_remaining` is
    the one the delivery team prefer, because it keeps the big grants moving. Both
    are reasonable; both leave money behind, which is the finding.
    """
    started = time.perf_counter()
    buckets = bucket_costs(costs)
    remaining = {grant.id: pence(grant.awarded) for grant in grants}
    overhead_left = {
        grant.id: pence(grant.overhead_allowance)
        if CostCategory.OVERHEADS in grant.eligible_categories
        else 0
        for grant in grants
    }
    monthly_left: dict[tuple[str, date], int] = {}

    allocations: dict[tuple[str, str], float] = {}
    claimed: dict[str, float] = defaultdict(float)

    for bucket in buckets:
        left = bucket.amount
        eligible = [grant for grant in grants if grant.covers(bucket.month, bucket.category)]
        if order == "earliest_expiry":
            eligible.sort(key=lambda grant: (grant.ends, grant.id))
        elif order == "largest_remaining":
            eligible.sort(key=lambda grant: (-remaining[grant.id], grant.id))
        else:  # pragma: no cover - guarded by the caller
            raise ValueError(f"unknown order {order!r}")

        for grant in eligible:
            if left <= 0:
                break
            capacity = remaining[grant.id]
            if bucket.category is CostCategory.OVERHEADS:
                capacity = min(capacity, overhead_left[grant.id])
            if grant.max_monthly_claim is not None:
                key = (grant.id, bucket.month)
                if key not in monthly_left:
                    monthly_left[key] = pence(grant.max_monthly_claim)
                capacity = min(capacity, monthly_left[key])
            take = min(left, capacity)
            if take <= 0:
                continue
            left -= take
            remaining[grant.id] -= take
            if bucket.category is CostCategory.OVERHEADS:
                overhead_left[grant.id] -= take
            if grant.max_monthly_claim is not None:
                monthly_left[(grant.id, bucket.month)] -= take
            allocations[(bucket.key, grant.id)] = pounds(take)
            claimed[grant.id] += take

    total_costs = sum(bucket.amount for bucket in buckets)
    total_claimed = sum(claimed.values())
    latest = max(bucket.month for bucket in buckets) if buckets else date(1970, 1, 1)
    return AllocationResult(
        strategy=strategy or f"greedy, {order.replace('_', ' ')}",
        allocations=allocations,
        claimed_by_grant={grant_id: pounds(value) for grant_id, value in claimed.items()},
        unclaimed_costs=pounds(total_costs - total_claimed),
        expired_funding=_expired(grants, claimed, latest),
        runtime_seconds=round(time.perf_counter() - started, 3),
    )


def ledger_end(latest: date) -> date:
    """The last day of the last month in the ledger."""
    if latest.month == 12:
        return date(latest.year, 12, 31)
    return date(latest.year, latest.month + 1, 1) - timedelta(days=1)


def _expired(grants: list[Grant], claimed: dict[str, float], latest: date) -> float:
    """Money handed back: awarded but unclaimed on grants whose window has closed.

    Grants still running are not counted — their money is not lost yet, which is the
    distinction that makes the figure honest.
    """
    total = 0
    closes_by = ledger_end(latest)
    for grant in grants:
        if grant.ends <= closes_by:
            total += max(0, pence(grant.awarded) - int(claimed.get(grant.id, 0)))
    return pounds(total)


def compare(costs: list[CostLine], grants: list[Grant]) -> dict[str, AllocationResult]:
    """The three strategies, on the same ledger."""
    return {
        "earliest expiry (today)": greedy_allocation(costs, grants, order="earliest_expiry"),
        "largest remaining": greedy_allocation(costs, grants, order="largest_remaining"),
        "optimal (flow)": optimal_allocation(costs, grants),
    }


def recovery_gap(results: dict[str, AllocationResult]) -> float:
    """How much more the optimiser claims than the rule the charity uses today."""
    today = results["earliest expiry (today)"].total_claimed
    best = results["optimal (flow)"].total_claimed
    return round(best - today, 2)
