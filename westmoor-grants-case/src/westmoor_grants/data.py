"""The Westmoor Trust's four years of bidding and spending, generated.

Westmoor is invented: a youth mental-health charity in the North East with about
£2.4m of income a year, most of it restricted. The generator is seeded, so every
figure in the business case can be reproduced, and messy in the ways a real charity's
records are messy: bids withdrawn at the last minute, grants that start before the
project does, cost lines with no project code, and an overheads line that most
funders will only partly pay for.
"""

from __future__ import annotations

from datetime import date, timedelta

import numpy as np

from .models import Bid, BidOutcome, CostCategory, CostLine, Funder, Grant

START = date(2023, 4, 1)  # the charity's financial year starts in April
THEMES = (
    "school counselling",
    "youth groups",
    "parent support",
    "crisis drop-in",
    "training for teachers",
    "peer mentoring",
)
PROJECTS = (
    "Riverbank schools",
    "Coast youth hubs",
    "Parentline",
    "Night Owl drop-in",
    "Teacher first aid",
    "Core",
)

FUNDERS: tuple[Funder, ...] = (
    Funder("nlcf", "National Lottery Community Fund", "lottery", 96_000, 0.15, 16),
    Funder("hcf", "Hadrian Community Foundation", "trust", 17_500, 0.10, 8),
    Funder("ccc", "County Council commissioning", "local authority", 132_000, 0.05, 12),
    Funder("bts", "Bridgewater Trust", "trust", 29_000, 0.12, 10),
    Funder("nrg", "Northern Energy plc", "corporate", 8_500, 0.00, 6),
    Funder("hlt", "Health Lottery Trust", "lottery", 38_000, 0.18, 14),
    Funder("sbf", "Seabank Family Fund", "trust", 5_800, 0.08, 6),
)

FUNDER_BY_ID = {funder.id: funder for funder in FUNDERS}


def _month_start(when: date) -> date:
    return when.replace(day=1)


def _add_months(when: date, months: int) -> date:
    month = when.month - 1 + months
    year = when.year + month // 12
    return date(year, month % 12 + 1, 1)


def generate_bids(
    years: int = 4, per_year: int = 230, seed: int = 20261231
) -> tuple[list[Bid], list[Grant]]:
    """Bids and the grants the won ones turned into.

    The win probability is a real logistic function of four things the charity can
    actually influence — how long the relationship has run, whether the bid was
    co-designed with the funder, whether match funding was in place, and how rushed
    it was — plus funder effects. The analysis later has to recover that, which is
    the point: a model that cannot find a signal that is genuinely there is no use.
    """
    rng = np.random.default_rng(seed)
    bids: list[Bid] = []
    grants: list[Grant] = []
    relationship: dict[str, float] = {funder.id: rng.uniform(0, 6) for funder in FUNDERS}
    prior: dict[str, int] = dict.fromkeys(relationship, 0)

    weights = np.array([0.34, 0.20, 0.08, 0.14, 0.10, 0.09, 0.05])
    for index in range(years * per_year):
        funder = FUNDERS[rng.choice(len(FUNDERS), p=weights)]
        day = START + timedelta(days=int(index / (years * per_year) * 365 * years))
        requested = float(
            np.clip(rng.lognormal(np.log(funder.typical_award), 0.55), 1_500, 250_000)
        )
        # The fundraising team is 1.6 full-time equivalents, about 370 working days a
        # year, so a bid has to average well under two days of writing.
        officer_days = float(np.clip(rng.gamma(1.5, 0.55) + requested / 140_000, 0.3, 14))
        co_designed = bool(rng.random() < 0.26 + 0.05 * min(relationship[funder.id], 5) / 5)
        match_funding = bool(rng.random() < 0.38)
        deadline_days_spare = int(np.clip(rng.gamma(2.0, 4.0), 0, 40))

        logit = (
            -2.78
            + 0.11 * min(relationship[funder.id], 8)
            + 0.20 * prior[funder.id] ** 0.5
            + 0.78 * co_designed
            + 0.40 * match_funding
            + 0.028 * deadline_days_spare
            - 0.55 * np.log1p(requested / funder.typical_award)
            + {"lottery": -0.35, "trust": 0.15, "local authority": -0.5, "corporate": 0.1}[
                funder.kind
            ]
        )
        probability = 1 / (1 + np.exp(-logit))
        draw = rng.random()
        if draw < 0.045:
            outcome = BidOutcome.WITHDRAWN
            awarded = 0.0
        elif rng.random() < probability:
            outcome = BidOutcome.WON
            # Funders rarely award the full ask.
            awarded = round(float(requested * rng.uniform(0.55, 1.0)), 2)
        else:
            outcome = BidOutcome.LOST
            awarded = 0.0

        bid = Bid(
            id=f"B{index + 1:04d}",
            funder_id=funder.id,
            theme=THEMES[int(rng.integers(len(THEMES)))],
            submitted=day,
            requested=round(requested, 2),
            officer_days=round(officer_days, 2),
            outcome=outcome,
            awarded=awarded,
            relationship_years=round(relationship[funder.id], 2),
            prior_awards=prior[funder.id],
            match_funding=match_funding,
            co_designed_with_funder=co_designed,
            deadline_days_spare=deadline_days_spare,
        )
        bids.append(bid)

        if outcome is BidOutcome.WON:
            prior[funder.id] += 1
            relationship[funder.id] += 0.25
            starts = _month_start(day + timedelta(weeks=funder.decision_weeks))
            months = int(rng.choice([12, 12, 18, 24, 36]))
            categories = _eligible_categories(rng, funder)
            grants.append(
                Grant(
                    id=f"G{len(grants) + 1:04d}",
                    funder_id=funder.id,
                    bid_id=bid.id,
                    awarded=awarded,
                    starts=starts,
                    ends=_add_months(starts, months) - timedelta(days=1),
                    eligible_categories=categories,
                    overhead_cap=funder.overhead_cap,
                    # Many funders pay in equal instalments and will not accept a
                    # claim bigger than the instalment, however much was spent.
                    max_monthly_claim=(
                        round(awarded / months * rng.uniform(0.85, 1.35), 2)
                        if rng.random() < 0.62
                        else None
                    ),
                )
            )
        relationship[funder.id] += 0.02

    return bids, grants


def _eligible_categories(rng: np.random.Generator, funder: Funder) -> frozenset[CostCategory]:
    """What a funder will pay for. Nobody funds everything, and most dislike premises."""
    always = {CostCategory.SESSIONS}
    optional = [
        # Not every funder will pay for staff: several of the trusts fund "activity,
        # not salaries", which is the single biggest cause of money going back.
        (CostCategory.STAFF, 0.72 if funder.kind != "trust" else 0.55),
        (CostCategory.TRAINING, 0.55),
        (CostCategory.TRAVEL, 0.60),
        (CostCategory.EQUIPMENT, 0.40),
        (CostCategory.PREMISES, 0.18 if funder.kind != "local authority" else 0.5),
    ]
    chosen = {category for category, chance in optional if rng.random() < chance}
    if funder.overhead_cap > 0:
        chosen.add(CostCategory.OVERHEADS)
    return frozenset(always | chosen)


def generate_costs(
    grants: list[Grant], months: int = 48, seed: int = 7, monthly_core: float = 196_000
) -> list[CostLine]:
    """The charity's monthly ledger: what the work actually costs, project by project.

    The scale is set from what has been won, so the two halves of the case line up:
    roughly 92% of the costs could in principle be claimed from somewhere, which is
    what makes the allocation question worth asking.
    """
    rng = np.random.default_rng(seed)
    lines: list[CostLine] = []
    mix = {
        CostCategory.STAFF: 0.52,
        CostCategory.SESSIONS: 0.17,
        CostCategory.TRAINING: 0.05,
        CostCategory.TRAVEL: 0.04,
        CostCategory.PREMISES: 0.07,
        CostCategory.EQUIPMENT: 0.03,
        CostCategory.OVERHEADS: 0.12,
    }
    index = 0
    for month_number in range(months):
        month = _add_months(START, month_number)
        # Delivery grows slowly and is busier in term time; it does not simply follow
        # the grants, which is exactly why the two sides have to be reconciled.
        growth = 1.0 + 0.028 * (month_number / 12)
        term_time = 1.08 if month.month in (1, 2, 3, 5, 6, 9, 10, 11) else 0.86
        scale = monthly_core * growth * term_time * rng.uniform(0.94, 1.06)
        for project in PROJECTS:
            project_share = 0.30 if project == "Core" else 0.14
            for category, share in mix.items():
                if project == "Core" and category in {CostCategory.SESSIONS}:
                    continue
                amount = scale * project_share * share * rng.uniform(0.7, 1.3)
                if amount < 50:
                    continue
                index += 1
                lines.append(
                    CostLine(
                        id=f"C{index:05d}",
                        project=project,
                        month=month,
                        category=category,
                        amount=round(float(amount), 2),
                    )
                )
    return lines


def summarise(bids: list[Bid], grants: list[Grant], costs: list[CostLine]) -> dict[str, float]:
    """The handful of figures the executive summary quotes."""
    submitted = [bid for bid in bids if bid.outcome is not BidOutcome.WITHDRAWN]
    won = [bid for bid in submitted if bid.won]
    return {
        "bids": len(bids),
        "submitted": len(submitted),
        "won": len(won),
        "win_rate": round(len(won) / len(submitted), 4),
        "requested": round(sum(bid.requested for bid in submitted), 2),
        "awarded": round(sum(grant.awarded for grant in grants), 2),
        "officer_days": round(sum(bid.officer_days for bid in bids), 1),
        "officer_days_on_losses": round(sum(bid.officer_days for bid in bids if not bid.won), 1),
        "costs": round(sum(line.amount for line in costs), 2),
    }
