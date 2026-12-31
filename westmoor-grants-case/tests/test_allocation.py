"""The allocation engine: the flow solver, the rules it is compared against, and an
independent check against a linear programme."""

from __future__ import annotations

from datetime import date

import pytest
from hypothesis import HealthCheck, given, settings
from hypothesis import strategies as st

from westmoor_grants import allocation
from westmoor_grants.allocation import (
    MinCostFlow,
    bucket_costs,
    greedy_allocation,
    optimal_allocation,
)
from westmoor_grants.models import CostCategory, CostLine, Grant

JAN = date(2027, 1, 1)
FEB = date(2027, 2, 1)
MAR = date(2027, 3, 1)


def cost(month: date, category: CostCategory, amount: float, project: str = "P") -> CostLine:
    return CostLine(
        id=f"{month:%Y%m}-{category}-{amount}",
        project=project,
        month=month,
        category=category,
        amount=amount,
    )


def grant(
    identifier: str,
    awarded: float,
    starts: date = JAN,
    ends: date = date(2027, 12, 31),
    categories: tuple[CostCategory, ...] = (CostCategory.STAFF, CostCategory.SESSIONS),
    overhead_cap: float = 0.0,
    monthly: float | None = None,
) -> Grant:
    return Grant(
        id=identifier,
        funder_id="f",
        bid_id="b",
        awarded=awarded,
        starts=starts,
        ends=ends,
        eligible_categories=frozenset(categories),
        overhead_cap=overhead_cap,
        max_monthly_claim=monthly,
    )


# --- the solver -------------------------------------------------------------


def test_the_flow_solver_finds_the_obvious_answer():
    flow = MinCostFlow()
    source, middle, sink = flow.add_node(), flow.add_node(), flow.add_node()
    flow.add_edge(source, middle, 10, 1)
    flow.add_edge(middle, sink, 4, 2)
    assert flow.solve(source, sink) == (4, 4 * 3)


def test_the_solver_prefers_the_cheaper_of_two_routes():
    flow = MinCostFlow()
    source, cheap, dear, sink = (flow.add_node() for _ in range(4))
    flow.add_edge(source, cheap, 3, 1)
    flow.add_edge(source, dear, 3, 9)
    flow.add_edge(cheap, sink, 3, 0)
    flow.add_edge(dear, sink, 3, 0)
    total_flow, total_cost = flow.solve(source, sink)
    assert total_flow == 6
    assert total_cost == 3 * 1 + 3 * 9


def test_a_disconnected_sink_carries_no_flow():
    flow = MinCostFlow()
    source, sink = flow.add_node(), flow.add_node()
    assert flow.solve(source, sink) == (0, 0)


def test_negative_capacity_is_refused():
    flow = MinCostFlow()
    source, sink = flow.add_node(), flow.add_node()
    with pytest.raises(ValueError, match="capacity"):
        flow.add_edge(source, sink, -1, 0)


# --- the rules the engine has to obey ---------------------------------------


def test_a_grant_never_pays_more_than_it_awarded():
    costs = [cost(JAN, CostCategory.STAFF, 9_000)]
    result = optimal_allocation(costs, [grant("G1", 4_000)])
    assert result.total_claimed == 4_000
    assert result.unclaimed_costs == 5_000


def test_a_cost_is_never_claimed_twice():
    costs = [cost(JAN, CostCategory.STAFF, 5_000)]
    result = optimal_allocation(costs, [grant("G1", 9_000), grant("G2", 9_000)])
    assert result.total_claimed == 5_000


def test_a_grant_will_not_pay_for_a_category_it_does_not_cover():
    costs = [cost(JAN, CostCategory.PREMISES, 2_000)]
    result = optimal_allocation(costs, [grant("G1", 9_000)])
    assert result.total_claimed == 0
    assert result.unclaimed_costs == 2_000


def test_a_cost_outside_the_grant_window_cannot_be_claimed():
    costs = [cost(MAR, CostCategory.STAFF, 1_000)]
    inside = optimal_allocation(costs, [grant("G1", 5_000, starts=JAN, ends=date(2027, 12, 31))])
    outside = optimal_allocation(costs, [grant("G1", 5_000, starts=JAN, ends=date(2027, 2, 28))])
    assert inside.total_claimed == 1_000
    assert outside.total_claimed == 0


def test_the_overhead_cap_is_respected():
    costs = [cost(JAN, CostCategory.OVERHEADS, 8_000)]
    with_overheads = grant(
        "G1",
        20_000,
        categories=(CostCategory.SESSIONS, CostCategory.OVERHEADS),
        overhead_cap=0.1,
    )
    result = optimal_allocation(costs, [with_overheads])
    assert result.total_claimed == 2_000  # 10% of £20,000
    assert result.unclaimed_costs == 6_000


def test_a_monthly_cap_spreads_a_claim_across_months():
    costs = [cost(JAN, CostCategory.STAFF, 6_000), cost(FEB, CostCategory.STAFF, 6_000)]
    capped = grant("G1", 12_000, monthly=4_000)
    result = optimal_allocation(costs, [capped])
    assert result.total_claimed == 8_000  # 4,000 a month, twice
    assert result.unclaimed_costs == 4_000


def test_the_optimiser_beats_the_rule_the_charity_uses_today():
    """The textbook trap: a grant that expires in February can only pay for staff,
    and a grant with months to run can pay for anything. Charge January's sessions to
    the flexible grant and February's staff cost has nowhere to go."""
    costs = [
        cost(JAN, CostCategory.SESSIONS, 5_000),
        cost(FEB, CostCategory.STAFF, 5_000),
    ]
    expiring = grant("SHORT", 5_000, ends=date(2027, 2, 28), categories=(CostCategory.STAFF,))
    flexible = grant(
        "LONG",
        5_000,
        ends=date(2027, 12, 31),
        categories=(CostCategory.STAFF, CostCategory.SESSIONS),
    )
    greedy = greedy_allocation(costs, [expiring, flexible], order="earliest_expiry")
    best = optimal_allocation(costs, [expiring, flexible])
    assert best.total_claimed == 10_000
    assert greedy.total_claimed <= best.total_claimed


def test_expired_funding_counts_only_grants_whose_window_has_closed():
    costs = [cost(JAN, CostCategory.STAFF, 1_000)]
    closed = grant("CLOSED", 10_000, ends=date(2027, 1, 31))
    running = grant("RUNNING", 10_000, ends=date(2029, 12, 31))
    result = optimal_allocation(costs, [closed, running])
    assert result.expired_funding == pytest.approx(9_000, abs=1)


def test_claims_add_up_per_grant():
    costs = [cost(JAN, CostCategory.STAFF, 3_000), cost(FEB, CostCategory.SESSIONS, 4_000)]
    grants = [grant("G1", 5_000), grant("G2", 5_000)]
    result = optimal_allocation(costs, grants)
    for grant_id, claimed in result.claimed_by_grant.items():
        total = sum(value for (_, gid), value in result.allocations.items() if gid == grant_id)
        assert total == pytest.approx(claimed, abs=0.01)
    assert result.claimed_for("missing") == 0.0


def test_nothing_to_do_is_handled():
    assert optimal_allocation([], []).total_claimed == 0
    assert optimal_allocation([cost(JAN, CostCategory.STAFF, 10)], []).unclaimed_costs == 10
    assert greedy_allocation([], []).total_claimed == 0


def test_an_unknown_greedy_order_is_refused():
    with pytest.raises(ValueError, match="unknown order"):
        greedy_allocation(
            [cost(JAN, CostCategory.STAFF, 1)], [grant("G1", 1)], order="alphabetical"
        )


def test_costs_are_bucketed_by_month_and_category():
    costs = [
        cost(JAN, CostCategory.STAFF, 100, project="A"),
        cost(JAN, CostCategory.STAFF, 250, project="B"),
        cost(JAN, CostCategory.TRAVEL, 40, project="A"),
    ]
    buckets = {bucket.key: bucket.amount for bucket in bucket_costs(costs)}
    assert buckets["2027-01:staff"] == 35_000  # pence
    assert buckets["2027-01:travel"] == 4_000


def test_pence_conversion_is_exact():
    assert allocation.pence(1234.56) == 123_456
    assert allocation.pounds(123_456) == 1234.56
    assert allocation.pounds(allocation.pence(0.1) + allocation.pence(0.2)) == 0.3


# --- properties and an independent check ------------------------------------

amounts = st.integers(min_value=1, max_value=40).map(lambda value: value * 500)


@settings(max_examples=40, deadline=None, suppress_health_check=[HealthCheck.too_slow])
@given(
    cost_amounts=st.lists(amounts, min_size=1, max_size=4),
    grant_amounts=st.lists(amounts, min_size=1, max_size=3),
    category_choice=st.lists(st.integers(0, 2), min_size=1, max_size=3),
)
def test_the_optimum_is_never_worse_than_either_rule(cost_amounts, grant_amounts, category_choice):
    categories = [CostCategory.STAFF, CostCategory.SESSIONS, CostCategory.TRAVEL]
    costs = [
        cost(JAN if index % 2 == 0 else FEB, categories[index % 3], amount, project=str(index))
        for index, amount in enumerate(cost_amounts)
    ]
    grants = [
        grant(
            f"G{index}",
            amount,
            ends=date(2027, 2, 28) if index % 2 else date(2027, 12, 31),
            categories=tuple(categories[: 1 + category_choice[index % len(category_choice)]]),
        )
        for index, amount in enumerate(grant_amounts)
    ]
    best = optimal_allocation(costs, grants).total_claimed
    for order in ("earliest_expiry", "largest_remaining"):
        assert greedy_allocation(costs, grants, order=order).total_claimed <= best + 1e-6
    assert best <= sum(cost_amounts) + 1e-6
    assert best <= sum(grant_amounts) + 1e-6


@settings(max_examples=15, deadline=None, suppress_health_check=[HealthCheck.too_slow])
@given(
    cost_amounts=st.lists(amounts, min_size=1, max_size=4),
    grant_amounts=st.lists(amounts, min_size=1, max_size=3),
)
def test_the_flow_answer_matches_a_linear_programme(cost_amounts, grant_amounts):
    """An independent check by a different method: the same problem written as an LP
    and handed to SciPy. If the hand-written flow solver were wrong, these would part
    company."""
    linprog = pytest.importorskip("scipy.optimize").linprog
    categories = [CostCategory.STAFF, CostCategory.SESSIONS]
    costs = [
        cost(JAN if index % 2 == 0 else FEB, categories[index % 2], amount, project=str(index))
        for index, amount in enumerate(cost_amounts)
    ]
    grants = [
        grant(
            f"G{index}",
            amount,
            ends=date(2027, 2, 28) if index % 2 else date(2027, 12, 31),
            categories=tuple(categories[: 1 + index % 2]),
        )
        for index, amount in enumerate(grant_amounts)
    ]
    buckets = bucket_costs(costs)
    pairs = [
        (bucket_index, grant_index)
        for bucket_index, bucket in enumerate(buckets)
        for grant_index, candidate in enumerate(grants)
        if candidate.covers(bucket.month, bucket.category)
    ]
    if not pairs:
        assert optimal_allocation(costs, grants).total_claimed == 0
        return

    objective = [-1.0] * len(pairs)
    rows, bounds = [], []
    for bucket_index, bucket in enumerate(buckets):
        rows.append([1.0 if pair[0] == bucket_index else 0.0 for pair in pairs])
        bounds.append(bucket.amount / 100)
    for grant_index, candidate in enumerate(grants):
        rows.append([1.0 if pair[1] == grant_index else 0.0 for pair in pairs])
        bounds.append(candidate.awarded)
    solution = linprog(objective, A_ub=rows, b_ub=bounds, bounds=(0, None))
    assert solution.success
    assert optimal_allocation(costs, grants).total_claimed == pytest.approx(-solution.fun, abs=0.02)
