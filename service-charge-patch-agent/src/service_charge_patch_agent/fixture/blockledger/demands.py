"""Whether a service-charge demand is payable.

- s21B: a demand must be accompanied by the summary of tenants' rights and obligations, and (s47 LTA
  1987) give the landlord's name and an address in England and Wales. Until both, it is not payable.
- s20B: costs incurred more than 18 months before the demand cannot be recovered unless the tenant
  was told in writing within those 18 months that they would be charged.
"""

from dataclasses import dataclass
from datetime import date

from .dates import add_months

MONTHS_LIMIT = 18


@dataclass(frozen=True)
class Demand:
    issued: date
    summary_of_rights_attached: bool
    landlord_address_given: bool


@dataclass(frozen=True)
class Cost:
    description: str
    incurred: date
    amount_pence: int
    notified: date | None = None


def demand_is_payable(demand: Demand) -> bool:
    return demand.summary_of_rights_attached and demand.landlord_address_given


def within_18_months(cost: Cost, demanded: date) -> bool:
    deadline = add_months(cost.incurred, MONTHS_LIMIT)
    if demanded <= deadline:
        return True
    return cost.notified is not None and cost.notified <= deadline


def recoverable_pence(costs: list[Cost], demand: Demand) -> int:
    if not demand_is_payable(demand):
        return 0
    return sum(c.amount_pence for c in costs if within_18_months(c, demand.issued))
