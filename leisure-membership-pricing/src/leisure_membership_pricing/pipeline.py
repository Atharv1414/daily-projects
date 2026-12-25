"""Run the whole review once: generate, clean, measure, evaluate, project, appraise."""

from __future__ import annotations

from dataclasses import dataclass

import pandas as pd

from . import capacity, cleaning, datagen, panel, pilot, scenarios
from . import config as c


@dataclass
class Results:
    extracts: datagen.Extracts
    spells: pd.DataFrame
    log: cleaning.CleaningLog
    panel: pd.DataFrame
    income: pd.DataFrame
    pilot: pilot.PilotResult
    naive_ratio: float
    rates: pd.DataFrame
    utilisation_today: pd.DataFrame
    peaks_today: pd.DataFrame
    base: scenarios.Baseline
    elasticities: scenarios.Elasticities
    appraisals: list[scenarios.Appraisal]
    recommended: scenarios.Appraisal | None
    focus: scenarios.Appraisal  # the recommended option, or the closest if none passes
    tornado: pd.DataFrame
    stress: pd.DataFrame
    break_even: float


def run(seed: int = c.SEED, scale: float = 1.0, n_boot: int = 4000) -> Results:
    ex = datagen.generate(seed=seed, scale=scale)
    spells, log = cleaning.clean_spells(ex.spells)
    pan = panel.monthly_panel(spells)
    prices = panel.current_prices(ex.prices)
    income = panel.monthly_income(pan, ex.prices)
    pil = pilot.evaluate(pan, n_boot=n_boot)

    june = pan[pan["month"] == pd.Period(c.SWIPE_MONTH, "M")]
    members_june = {(r.centre, r.tier): float(r.members) for r in june.itertuples()}
    rates = capacity.visit_rates(ex.swipes, members_june)
    util = capacity.utilisation(rates, members_june)

    base = scenarios.baseline(spells, pan, prices)
    el = scenarios.Elasticities.from_pilot(pil)
    appraisals = scenarios.appraise(base, el, rates)
    rec = scenarios.recommend(appraisals)
    focus = rec or scenarios.closest(appraisals)
    option = focus.projection.option
    return Results(
        extracts=ex,
        spells=spells,
        log=log,
        panel=pan,
        income=income,
        pilot=pil,
        naive_ratio=pilot.naive_before_after(pan),
        rates=rates,
        utilisation_today=util,
        peaks_today=capacity.peak_summary(util),
        base=base,
        elasticities=el,
        appraisals=appraisals,
        recommended=rec,
        focus=focus,
        tornado=scenarios.tornado(option, base, pil, rates),
        stress=scenarios.stress(option, base, pil, rates),
        break_even=scenarios.break_even_churn(option, base, el, rates),
    )
