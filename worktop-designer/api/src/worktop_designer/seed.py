"""Demo data: six months of workshop weeks, already partly booked, and a sample quote."""

from __future__ import annotations

from datetime import date, timedelta

from sqlalchemy import update
from sqlalchemy.engine import Engine

from . import quotes, workshop
from .config import Settings
from .db import workshop_weeks
from .design import Design

# Share of each week already booked, from this week onwards (per cent).
BOOKED_PERCENT = [100, 97, 93, 88, 79, 64, 52, 38, 27, 15, 9, 4]

SAMPLE_REF = "AJ-K7TCH3"

SAMPLE_DESIGNS = [
    (
        {
            "shape": "l",
            "runs": [{"length": 3200, "depth": 620}, {"length": 2100, "depth": 620}],
            "timber": "oak",
            "thickness": 40,
            "edge": "square",
            "finish": "oil",
            "cutouts": [{"kind": "sink-inset", "piece": 0, "offset": 1300}],
            "postcode": "S11 8YA",
            "fitting": False,
        },
        "First drawing",
    ),
    (
        {
            "shape": "l",
            "runs": [{"length": 3200, "depth": 620}, {"length": 2100, "depth": 620}],
            "timber": "oak",
            "thickness": 40,
            "edge": "pencil",
            "finish": "hardwax",
            "cutouts": [
                {"kind": "sink-undermount", "piece": 0, "offset": 1300},
                {"kind": "tap", "piece": 0, "offset": 1800},
                {"kind": "hob", "piece": 1, "offset": 800},
            ],
            "postcode": "S11 8YA",
            "fitting": True,
        },
        "Undermount sink, hob moved to the return, fitted",
    ),
]


def seed(engine: Engine, settings: Settings, today: date, with_sample: bool = True) -> None:
    first = workshop.monday(today)
    workshop.ensure_weeks(engine, settings, first, 26)
    with engine.begin() as conn:
        for i, pct in enumerate(BOOKED_PERCENT):
            booked = settings.weekly_capacity_tenths * pct // 100
            conn.execute(
                update(workshop_weeks)
                .where(workshop_weeks.c.week_start == first + timedelta(weeks=i))
                .values(booked_tenths=booked)
            )
    if with_sample:
        first_design, _ = SAMPLE_DESIGNS[0]
        quotes.create_quote(
            engine,
            Design.model_validate(first_design),
            "Sam Okafor",
            "sam@example.com",
            ref=SAMPLE_REF,
        )
        for revision, (design, note) in enumerate(SAMPLE_DESIGNS[1:], start=1):
            quotes.revise_quote(engine, SAMPLE_REF, revision, Design.model_validate(design), note)
