"""Runs the whole analysis once and keeps the results together."""

from __future__ import annotations

from dataclasses import dataclass

import pandas as pd

from . import cleaning, datagen, demand, finance, linkage, staffing
from . import config as c


@dataclass(frozen=True)
class Results:
    raw: pd.DataFrame
    log: cleaning.CleaningLog
    window: linkage.Window
    score: linkage.LinkScore
    contacts: pd.DataFrame
    summary: demand.DemandSummary
    causes: pd.DataFrame
    pilot: demand.PilotResult
    profile: staffing.Profile
    base: finance.Baseline
    options: pd.DataFrame
    shortcut: dict[str, float]
    risk: finance.MonteCarlo
    recommended: c.Option | None  # None means do nothing
    tornado: pd.DataFrame
    break_even: float | None


def run(customers: int = c.CUSTOMERS, seed: int = c.SEED, draws: int = 10_000) -> Results:
    raw = datagen.export(datagen.generate(customers, seed), seed)
    cleaned, log = cleaning.clean(raw)
    window = linkage.choose_window(cleaned)
    linked = linkage.link(cleaned, window.days)
    score = linkage.score(linked, raw)
    contacts = demand.classify(linked)
    causes = demand.by_cause(contacts)
    pilot = demand.evaluate_pilot(contacts, window.days)
    profile = staffing.build_profile(contacts, datagen.open_days())
    base = finance.Baseline(causes, staffing.StaffingCurve(profile), pilot)
    options = finance.appraise(base)
    risk = finance.monte_carlo(base, draws, seed)
    # The option with the best average across the drawn worlds, not the best single estimate.
    average = risk.npvs.mean()
    leading = next(o for o in c.OPTIONS if o.id == average.idxmax())
    return Results(
        raw=raw,
        log=log,
        window=window,
        score=score,
        contacts=contacts,
        summary=demand.summarise(contacts, window.days),
        causes=causes,
        pilot=pilot,
        profile=profile,
        base=base,
        options=options,
        shortcut={o.id: finance.spreadsheet_npv(o, base) for o in c.OPTIONS},
        risk=risk,
        recommended=leading if average.max() > 0 else None,
        tornado=finance.tornado(leading, base),
        break_even=finance.break_even_strength(leading, base),
    )
