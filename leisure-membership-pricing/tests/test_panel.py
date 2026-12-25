import pandas as pd
from conftest import make_spells

from leisure_membership_pricing.panel import current_prices, monthly_panel


def cell(panel, centre, tier, month):
    row = panel[
        (panel["centre"] == centre) & (panel["tier"] == tier) & (panel["month"] == pd.Period(month, "M"))
    ]
    return row.iloc[0]


def test_counts_on_a_hand_built_example():
    spells = make_spells(
        [
            (1, "Hollinsby", "standard", "2023-05-01", "2024-03-31", "switched"),
            (1, "Hollinsby", "off_peak", "2024-04-01", None, "active"),
            (2, "Hollinsby", "standard", "2024-02-14", "2024-04-30", "left"),
            (3, "Hollinsby", "standard", "2023-01-01", None, "active"),
        ]
    )
    p = monthly_panel(spells)
    jan, feb, mar, apr, may = (
        cell(p, "Hollinsby", "standard", m) for m in ("2024-01", "2024-02", "2024-03", "2024-04", "2024-05")
    )
    assert (jan.members, feb.members, mar.members, apr.members, may.members) == (2, 3, 3, 2, 1)
    assert feb.joiners == 1 and jan.joiners == 0  # member 1's first spell started before 2024
    assert mar.downgrades == 1 and apr.leavers == 1
    assert cell(p, "Hollinsby", "off_peak", "2024-04").members == 1
    assert cell(p, "Hollinsby", "off_peak", "2024-04").joiners == 0  # a tier change isn't a join


def test_panel_is_complete_and_consistent(results):
    p = results.panel
    assert len(p) == 6 * 4 * 30
    assert (p["members"] >= 0).all()
    assert (p["leavers"] + p["downgrades"] <= p["members"]).all()
    total_left = (results.spells["status"] == "left").sum()
    assert p["leavers"].sum() == total_left


def test_price_in_force_follows_effective_dates(results):
    prices = results.extracts.prices
    before = current_prices(prices, "2025-06")
    after = current_prices(prices, "2025-07")
    assert before[("Wexcombe", "standard")] == 36.0
    assert after[("Wexcombe", "standard")] == 39.0
    assert after[("Hollinsby", "standard")] == 36.0
