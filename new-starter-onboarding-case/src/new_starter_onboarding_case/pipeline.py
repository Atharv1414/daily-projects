"""Runs the whole analysis once and returns everything the report and the tests need."""

from __future__ import annotations

from dataclasses import dataclass, replace

import numpy as np
import pandas as pd

from . import cleaning, finance, mining, outcomes, simulation
from .config import ROLES, Settings


@dataclass
class Results:
    settings: Settings
    raw: pd.DataFrame
    log: pd.DataFrame
    cleaning: cleaning.CleaningLog
    cases: pd.DataFrame
    variants: pd.DataFrame
    dfg: pd.DataFrame
    stages: pd.DataFrame
    critical: pd.Series
    conformance: float
    breaches: pd.Series
    outcomes: dict
    current: list
    future: list
    calibration: pd.DataFrame
    per_hire: finance.PerHire
    benefits: dict
    flows: pd.DataFrame
    cash_flows: pd.DataFrame
    tornado: pd.DataFrame
    scenarios: pd.DataFrame
    monte_carlo: np.ndarray


def run(settings: Settings | None = None, draws: int = 5_000) -> Results:
    from .datagen import generate

    settings = settings or Settings()
    raw, hires = generate(settings)
    log, clog = cleaning.clean_log(raw)
    cases = mining.case_table(log, cleaning.clean_hires(hires))
    out = outcomes.summary(cases)
    conf = mining.conformance(log)
    current = simulation.simulate(simulation.CURRENT, seed=settings.seed)
    future = simulation.simulate(simulation.FUTURE, seed=settings.seed)
    started = cases[cases["status"] == "started"]
    observed = {
        "median_days": out["median_days_to_start"],
        "p90_days": out["p90_days_to_start"],
        "on_time": out["on_time"],
        "ready": out["day_one_ready"],
    }
    sim_now = simulation.summarise(current)
    calibration = pd.DataFrame(
        {
            "observed": observed,
            "simulated current": {k: sim_now[k] for k in observed},
            "simulated future": {k: simulation.summarise(future)[k] for k in observed},
        }
    )
    billable = started["role"].map(lambda r: ROLES[r]["billable"])
    lost = float(
        started.loc[(started["day_one_ready"] == 0) & billable, "billable_days_lost"].mean()
    )
    p = finance.per_hire(
        current, future, out["withdrawal_model"], out["attrition_model"], cases, lost
    )
    f = settings.finance
    flows = finance.cash_flows(p, f)
    cash_only = finance.cash_flows(p, replace(f, hr_admin_hour_cost=0.0))
    return Results(
        settings=settings,
        raw=raw,
        log=log,
        cleaning=clog,
        cases=cases,
        variants=mining.variants(log),
        dfg=mining.directly_follows(log),
        stages=mining.stage_times(cases),
        critical=mining.critical_path(cases),
        conformance=float(conf["conforms"].mean()),
        breaches=(~conf.drop(columns="conforms")).mean().sort_values(ascending=False),
        outcomes=out,
        current=current,
        future=future,
        calibration=calibration,
        per_hire=p,
        benefits=finance.annual_benefit(p, f),
        flows=flows,
        cash_flows=cash_only,
        tornado=finance.tornado(p, f),
        scenarios=finance.scenarios(p, f),
        monte_carlo=finance.monte_carlo(p, f, draws=draws),
    )
