"""UK inheritance tax on an estate, in whole pounds. The model never does this sum.

Thresholds are the ones frozen until April 2030. Left out: gifts in the last seven years, business
and agricultural relief, trusts and the downsizing addition.
"""

from __future__ import annotations

from dataclasses import dataclass

NIL_RATE_BAND = 325_000
RESIDENCE_BAND = 175_000
TAPER_STARTS = 2_000_000
RATE = 40
CHARITY_RATE = 36  # when at least a tenth of the taxable part goes to charity


@dataclass(frozen=True)
class Will:
    """Who gets what. Legacies come out first, then the spouse's share of the rest."""

    spouse_percent: int = 0
    charity_pounds: int = 0
    home_to_descendants: bool = False
    # Share of a late spouse's own allowances that was never used, from 0 to 100.
    transferred_percent: int = 0


@dataclass(frozen=True)
class TaxSum:
    gross: int
    debts: int
    net: int
    to_spouse: int
    to_charity: int
    nil_rate: int
    residence: int
    taxable: int
    rate: int
    due: int

    def as_dict(self) -> dict[str, int]:
        return dict(self.__dict__)


def inheritance_tax(gross: int, home: int, debts: int, will: Will) -> TaxSum:
    net = max(0, gross - debts)
    to_charity = min(will.charity_pounds, net)
    to_spouse = (net - to_charity) * will.spouse_percent // 100
    exposed = net - to_charity - to_spouse

    share = 100 + will.transferred_percent
    nil_rate = NIL_RATE_BAND * share // 100
    residence = 0
    if will.home_to_descendants:
        # The extra allowance for a home shrinks by £1 for each £2 the estate is over £2 million.
        allowance = max(0, RESIDENCE_BAND * share // 100 - max(0, net - TAPER_STARTS) // 2)
        residence = min(allowance, home * (100 - will.spouse_percent) // 100)

    taxable = max(0, exposed - nil_rate - residence)
    # The test for the lower rate looks at the estate before the residence allowance.
    baseline = max(0, net - to_spouse - nil_rate)
    rate = CHARITY_RATE if to_charity > 0 and to_charity * 10 >= baseline else RATE
    return TaxSum(
        gross=gross,
        debts=debts,
        net=net,
        to_spouse=to_spouse,
        to_charity=to_charity,
        nil_rate=nil_rate,
        residence=residence,
        taxable=taxable,
        rate=rate,
        due=taxable * rate // 100,
    )
