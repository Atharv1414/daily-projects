import numpy as np
import pytest

from new_starter_onboarding_case import simulation as sim


def test_same_seed_same_year():
    a = sim.summarise(sim.simulate(sim.CURRENT, hires=300, seed=4))
    b = sim.summarise(sim.simulate(sim.CURRENT, hires=300, seed=4))
    assert a == b


def test_current_state_is_calibrated_to_the_log(results):
    cal = results.calibration
    obs, model = cal["observed"], cal["simulated current"]
    assert model["median_days"] == pytest.approx(obs["median_days"], abs=3)
    assert model["ready"] == pytest.approx(obs["ready"], abs=0.12)


def test_future_state_is_faster_and_readier(results):
    cal = results.calibration
    assert cal.loc["median_days", "simulated future"] < cal.loc["median_days", "simulated current"]
    assert cal.loc["ready", "simulated future"] > cal.loc["ready", "simulated current"] + 0.15


def test_nobody_starts_before_the_standard_or_before_clearance():
    for r in sim.simulate(sim.CURRENT, hires=200, seed=2):
        assert r.days_to_start >= 14
        assert r.days_to_start >= r.done["Book induction"]


def test_fewer_administrators_means_longer_waits():
    # The median is a whole number of days and often ties, so compare the share who start on time.
    def on_time(admins: int) -> float:
        design = sim.with_admins(sim.CURRENT, admins)
        runs = [sim.summarise(sim.simulate(design, hires=600, seed=s)) for s in (3, 4, 5)]
        return float(np.mean([r["on_time"] for r in runs]))

    assert on_time(1) < on_time(4)


def test_role_specific_steps_only_run_when_needed():
    results = sim.simulate(sim.CURRENT, hires=300, seed=8)
    office = [r for r in results if r.role == "Office and support"]
    security = [r for r in results if r.role == "Security officer"]
    assert all("Verify SIA licence" not in r.done for r in office)
    assert all("Verify SIA licence" in r.done for r in security)
    assert all("IT account ready" in r.done for r in office)
    assert np.mean([r.admin_minutes for r in office]) > 0
