"""A messy, realistic onboarding event log and an HR hires extract.

Each hire walks through the current paper-and-email process. Durations come from lognormal
distributions, slower in the September and January hiring peaks, with rework (contracts sent
twice, right-to-work checks rejected, DBS applications returned). Candidates who wait too long
withdraw, and new starters who arrive with no kit or no pay set-up leave sooner. The log then
gets the problems real HR exports have: duplicate rows, renamed activities, missing and
impossible timestamps, and cases still in progress at the extract date.
"""

from __future__ import annotations

from datetime import date, datetime, time, timedelta

import numpy as np
import pandas as pd

from .config import DATA_END, DATA_START, REGIONS, ROLES, TARGET_DAYS, Settings

ALIASES = {
    "Right-to-work check passed": ["RTW check passed", "Right to work check - passed"],
    "Contract signed": ["Contract Signed", "contract signed (DocuSign)"],
    "References received": ["Refs received"],
}


def _lognormal(rng: np.random.Generator, median: float, sigma: float = 0.6) -> float:
    return float(median * np.exp(sigma * rng.standard_normal()))


def _busy(day: date) -> float:
    """HR is slower in the hiring peaks (September, January) and in August holidays."""
    return {1: 1.35, 8: 1.2, 9: 1.45, 10: 1.15}.get(day.month, 1.0)


def _offer_dates(rng: np.random.Generator, n: int) -> list[date]:
    span = (DATA_END - DATA_START).days
    days = []
    while len(days) < n:
        d = DATA_START + timedelta(days=int(rng.integers(0, span)))
        if d.weekday() >= 5:
            continue
        if rng.random() < _busy(d) / 1.45:  # more offers in peak months
            days.append(d)
    return sorted(days)


def _at(day: date, offset_days: float) -> datetime:
    moment = datetime.combine(day, time(9, 0)) + timedelta(days=offset_days)
    hour = 8 + (moment.minute + moment.hour * 7) % 9  # office hours, deterministic spread
    return moment.replace(hour=hour, minute=(moment.second * 7) % 60, second=0)


def simulate_case(
    rng: np.random.Generator, case_id: str, role: str, offer: date
) -> tuple[list[tuple[str, float, str]], dict]:
    """One hire through the current process. Returns events as (activity, day offset,
    resource) and the hire's outcome."""
    spec = ROLES[role]
    k = _busy(offer)
    ev: list[tuple[str, float, str]] = [("Offer accepted", 0.0, "Recruiter")]
    t = _lognormal(rng, 1.4 * k)
    ev.append(("Contract sent", t, "HR admin"))
    signed = t + _lognormal(rng, 2.4)
    if rng.random() < 0.06:  # wrong rate or site on the contract: sent again
        ev.append(("Contract sent", signed, "HR admin"))
        signed += _lognormal(rng, 2.0)
    ev.append(("Contract signed", signed, "Candidate"))

    rtw = signed + _lognormal(rng, 4.2 * k, 0.5)  # in-person check at a branch
    if rng.random() < 0.07:  # document out of date or wrong type
        ev.append(("Right-to-work check rejected", rtw, "Branch"))
        rtw += _lognormal(rng, 5.0)
    ev.append(("Right-to-work check passed", rtw, "Branch"))

    ref_req = signed + _lognormal(rng, 1.0 * k)
    ref_got = ref_req + _lognormal(rng, 6.0, 0.75)
    ev += [
        ("References requested", ref_req, "HR admin"),
        ("References received", ref_got, "Referee"),
    ]
    clear = max(rtw, ref_got)

    if rng.random() < spec["dbs"]:
        sub = rtw + _lognormal(rng, 2.0 * k)
        ev.append(("DBS check submitted", sub, "HR admin"))
        done = sub + _lognormal(rng, 9.0, 0.55)
        if rng.random() < 0.04:  # address history incomplete: returned
            ev.append(("DBS check returned", done, "DBS"))
            done += _lognormal(rng, 7.0)
        ev.append(("DBS check cleared", done, "DBS"))
        clear = max(clear, done)
    if spec["sia"]:
        sia = rtw + _lognormal(rng, 3.0)
        ev.append(("SIA licence verified", sia, "Compliance"))
        clear = max(clear, sia)

    payroll = max(rtw, ref_got) + _lognormal(rng, 2.2 * k)
    ev.append(("Payroll set up", payroll, "Payroll"))
    kit_order = rtw + _lognormal(rng, 2.0 * k)
    kit_in = kit_order + _lognormal(rng, 5.0, 0.5)
    ev += [("Kit ordered", kit_order, "HR admin"), ("Kit delivered", kit_in, "Supplier")]
    it_done = None
    if spec["it"]:
        # IT is often asked late: a fifth of requests go in only once the start date is set.
        it_req = signed + (_lognormal(rng, 3.0) if rng.random() > 0.2 else _lognormal(rng, 12.0))
        it_done = it_req + _lognormal(rng, 3.0)
        ev += [("IT account requested", it_req, "HR admin"), ("IT account created", it_done, "IT")]

    induction = clear + _lognormal(rng, 1.2 * k)
    ev.append(("Induction booked", induction, "HR admin"))
    planned = float(TARGET_DAYS)
    start = max(planned, induction + 1.0)
    start = float(np.ceil(start))  # people start at the start of a day
    if start > planned + 0.5:
        ev.append(("Start date moved", induction, "HR admin"))

    wait = start
    # Candidates waiting long take other jobs: the chance rises with the wait.
    p_withdraw = 1 / (1 + np.exp(-(-3.3 + 0.085 * (wait - TARGET_DAYS))))
    if rng.random() < p_withdraw:
        when = float(rng.uniform(0.35, 0.95)) * wait
        kept = [e for e in ev if e[1] < when]
        kept.append(("Candidate withdrew", when, "Candidate"))
        return kept, {"outcome": "withdrew", "withdrew_day": when}

    ev.append(("First day", start, "Site manager"))
    ready = payroll <= start and kit_in <= start and (it_done is None or it_done <= start)
    logit = np.log(spec["attrition"] / (1 - spec["attrition"]))
    logit += (0.0 if ready else 0.62) + 0.012 * (wait - TARGET_DAYS)
    left = rng.random() < 1 / (1 + np.exp(-logit))
    lost = 0 if ready or not spec["billable"] else 1 + int(rng.poisson(1.4))
    return ev, {
        "outcome": "started",
        "start_day": start,
        "left_within_90": bool(left),
        "billable_days_lost": lost,
    }


def generate(settings: Settings | None = None) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Returns (event log, hires extract), both messy in the ways real exports are."""
    settings = settings or Settings()
    rng = np.random.default_rng(settings.seed)
    roles = list(ROLES)
    shares = np.array([ROLES[r]["share"] for r in roles])
    events: list[dict] = []
    hires: list[dict] = []
    end = datetime.combine(DATA_END, time(23, 59))
    for i, offer in enumerate(_offer_dates(rng, settings.hires)):
        case = f"BFG-{offer.year % 100}-{i + 1:05d}"
        role = str(rng.choice(roles, p=shares / shares.sum()))
        region = str(rng.choice(REGIONS, p=[0.24, 0.2, 0.18, 0.15, 0.13, 0.1]))
        ev, outcome = simulate_case(rng, case, role, offer)
        for activity, offset, resource in ev:
            ts = _at(offer, offset)
            if ts > end:
                continue  # not happened yet at the extract date
            events.append(
                {"case_id": case, "activity": activity, "timestamp": ts, "resource": resource}
            )
        row = {
            "case_id": case,
            "role": role,
            "region": region,
            "offer_date": offer,
            "planned_start": offer + timedelta(days=TARGET_DAYS),
        }
        if outcome["outcome"] == "started":
            start = offer + timedelta(days=outcome["start_day"])
            if start > DATA_END:
                row["status"] = "in progress"
            else:
                row.update(
                    status="started",
                    start_date=start,
                    billable_days_lost=outcome["billable_days_lost"],
                )
                # 90-day retention is only known once 90 days have passed.
                if (DATA_END - start).days >= 90:
                    row["left_within_90"] = outcome["left_within_90"]
        else:
            withdrew = offer + timedelta(days=outcome["withdrew_day"])
            row["status"] = "withdrew" if withdrew <= DATA_END else "in progress"
        hires.append(row)
    log = pd.DataFrame(events)
    log = _make_messy(rng, log)
    return log, pd.DataFrame(hires)


def _make_messy(rng: np.random.Generator, log: pd.DataFrame) -> pd.DataFrame:
    n = len(log)
    dupes = log.sample(frac=0.015, random_state=int(rng.integers(1 << 30)))
    log = pd.concat([log, dupes], ignore_index=True)
    for canonical, variants in ALIASES.items():
        mask = (log["activity"] == canonical) & (rng.random(len(log)) < 0.25)
        log.loc[mask, "activity"] = rng.choice(variants, size=int(mask.sum()))
    log["timestamp"] = log["timestamp"].astype("object")
    missing = rng.random(len(log)) < 0.012
    log.loc[missing, "timestamp"] = None
    # A system clock reset: a few rows stamped 1 January 1970.
    epoch = rng.random(len(log)) < 0.002
    log.loc[epoch, "timestamp"] = datetime(1970, 1, 1)
    log["timestamp"] = pd.to_datetime(log["timestamp"])
    assert len(log) >= n
    return log.sample(frac=1.0, random_state=7).reset_index(drop=True)
