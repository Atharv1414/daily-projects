import pytest

from dealer_group_performance_bi import kpis


def test_scorecard_has_five_sites_and_a_group_row_last(con):
    card = kpis.scorecard(con)
    assert list(card.site_name)[-1] == "Group"
    assert card.is_total.sum() == 1 and len(card) == 6


def test_group_units_equal_sum_of_sites(con):
    card = kpis.scorecard(con)
    sites, group = card[~card.is_total], card[card.is_total].iloc[0]
    assert sites.new_units.sum() == group.new_units
    assert sites.used_units.sum() == group.used_units
    assert sites.vehicle_gross.sum() == pytest.approx(group.vehicle_gross, abs=0.05)


def test_planted_patterns_are_found(con):
    card = kpis.scorecard(con).set_index("site_name")
    assert card.used_stock_over_90.idxmax() == "Harrogate"
    assert card.finance_penetration.idxmax() == "York"
    assert card.finance_penetration.idxmin() == "Wakefield"
    assert card.efficiency.idxmin() == "Halifax"


def test_used_margin_falls_with_age(con):
    gpu = kpis.used_margin_by_age(con).set_index("age_band").total_gpu
    assert gpu["0-29"] > gpu["30-59"] > gpu["60-89"] > gpu["90+"]


def test_productivity_is_efficiency_times_utilisation(con):
    ws = kpis.workshop_by_site(con)
    assert (ws.efficiency * ws.utilisation - ws.productivity).abs().max() < 0.001


def test_aged_stock_list_respects_threshold_and_order(con):
    df = kpis.aged_stock_list(con, "Harrogate", 60)
    assert len(df) > 0
    assert (df.days_in_stock >= 60).all()
    assert df.days_in_stock.is_monotonic_decreasing


def test_stock_ageing_totals_match_the_drill_down(con):
    ageing = kpis.stock_ageing(con)
    over_90 = ageing[(ageing.site_name == "Harrogate") & (ageing.age_band == "90+")].vehicles.sum()
    assert over_90 == len(kpis.aged_stock_list(con, "Harrogate", 90))


def test_technician_league_ranks_by_productivity(con):
    league = kpis.technician_league(con, "Halifax")
    assert len(league) == 6
    assert league.productivity.is_monotonic_decreasing
    assert league.productivity_rank.iloc[0] == 1


def test_monthly_sales_filter_by_site_sums_to_group(con):
    group = kpis.monthly_sales(con).units.sum()
    by_site = sum(
        kpis.monthly_sales(con, s).units.sum() for s in ["Leeds", "York", "Harrogate", "Wakefield", "Halifax"]
    )
    assert group == by_site


def test_aged_stock_cost_is_positive(con):
    lost = kpis.aged_stock_cost(con)
    assert lost["units"] > 0 and lost["gross_lost"] > 0
