import numpy as np

from leisure_membership_pricing import capacity
from leisure_membership_pricing import config as c


def test_off_peak_members_never_swipe_in_at_peak(results):
    s = results.extracts.swipes
    peak = s[(s["tier"] == "off_peak") & (s["day_type"] == "weekday") & s["hour"].isin(c.PEAK_HOURS)]
    assert peak["visits"].sum() == 0


def test_june_2026_day_counts():
    assert capacity.day_counts("2026-06") == {"weekday": 22, "weekend": 8}


def test_utilisation_scales_with_members(results):
    stock = results.base.stock
    double = {k: 2 * v for k, v in stock.items()}
    u1 = capacity.utilisation(results.rates, stock)
    u2 = capacity.utilisation(results.rates, double)
    assert np.allclose(u2["utilisation"], 2 * u1["utilisation"])


def test_rates_reproduce_observed_visits(results):
    u = results.utilisation_today
    s = results.extracts.swipes
    days = capacity.day_counts()
    obs = s.groupby(["centre", "day_type", "hour"])["visits"].sum().reset_index()
    obs["people"] = obs["visits"] / obs["day_type"].map(days)
    merged = u.merge(obs, on=["centre", "day_type", "hour"], suffixes=("", "_obs"))
    assert np.allclose(merged["people"], merged["people_obs"])


def test_stanbury_cross_is_the_crowded_gym(results):
    top = results.peaks_today.iloc[0]
    assert top["centre"] == "Stanbury Cross"
    assert top["peak_utilisation"] > c.MAX_PEAK_UTILISATION
    assert top["busiest_hour"] in c.PEAK_HOURS
    assert (results.peaks_today["peak_utilisation"].iloc[1:] < 0.9).all()
