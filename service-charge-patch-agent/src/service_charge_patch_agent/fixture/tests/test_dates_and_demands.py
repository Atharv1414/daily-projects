from datetime import date

from blockledger.dates import add_months, next_demand_date
from blockledger.demands import Cost, Demand, demand_is_payable, recoverable_pence


def test_lady_day_is_the_first_demand_of_the_year():
    assert next_demand_date(date(2026, 1, 1)) == date(2026, 3, 25)


def test_add_months_clamps_to_month_end():
    assert add_months(date(2025, 8, 31), 6) == date(2026, 2, 28)


def test_demand_needs_summary_and_address():
    assert demand_is_payable(Demand(date(2026, 3, 25), True, False)) is False
    assert demand_is_payable(Demand(date(2026, 3, 25), True, True)) is True


def test_costs_within_18_months_are_recoverable():
    demand = Demand(date(2026, 4, 1), True, True)
    costs = [Cost("roof survey", date(2025, 1, 10), 1200_00)]
    assert recoverable_pence(costs, demand) == 1200_00


def test_old_costs_need_a_notice():
    demand = Demand(date(2026, 9, 29), True, True)
    costs = [Cost("lift repair", date(2025, 1, 10), 800_00), Cost("gutters", date(2026, 5, 1), 150_00)]
    assert recoverable_pence(costs, demand) == 150_00
