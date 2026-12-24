"""A year of contacts, with the faults a real export has.

Problems start contacts. A problem that isn't settled usually comes back, often under a different
code. `truth` keeps which problem each row really belongs to. The analysis never sees it, and the
tests use it to score the linkage.
"""

from __future__ import annotations

from datetime import timedelta

import numpy as np
import pandas as pd

from . import config as c

_VARIANTS = {
    "bill_high": ["bill_high", "BILL HIGH", "Bill-High", "bill_high "],
    "bill_estimated": ["bill_estimated", "EST BILL", "bill_est"],
    "moving": ["moving", "COT", "Change of tenancy"],
    "smart_fault": ["smart_fault", "SMETS fault", "smart fault"],
}


def open_days() -> np.ndarray:
    days = pd.bdate_range(c.YEAR_START, c.YEAR_END)
    return days[~days.isin(pd.to_datetime(list(c.BANK_HOLIDAYS)))].to_numpy()


def _day_weights(days: np.ndarray) -> np.ndarray:
    d = pd.DatetimeIndex(days)
    winter = 1 + 0.28 * np.cos(2 * np.pi * (d.day_of_year.to_numpy() - 20) / 365)
    weekday = np.array([1.24, 1.06, 0.98, 0.93, 0.79])[d.day_of_week]
    weights = winter * weekday
    return weights / weights.sum()


def _slot_weights() -> np.ndarray:
    hours = c.OPEN_HOUR + (np.arange(c.SLOTS_PER_DAY) + 0.5) / 2
    shape = (
        0.45
        + np.exp(-(((hours - 10.3) / 1.7) ** 2))
        + 0.62 * np.exp(-(((hours - 14.6) / 1.9) ** 2))
    )
    return shape / shape.sum()


def _times(rng: np.random.Generator, n: int) -> np.ndarray:
    """Seconds after midnight."""
    slot = rng.choice(c.SLOTS_PER_DAY, size=n, p=_slot_weights())
    return c.OPEN_HOUR * 3600 + slot * 1800 + rng.integers(0, 1800, n)


def generate(customers: int = c.CUSTOMERS, seed: int = c.SEED) -> pd.DataFrame:
    """The clean truth: one row per contact."""
    rng = np.random.default_rng(seed)
    days = open_days()
    day_ns = days.astype("datetime64[s]").astype(np.int64)

    # Some customers are far more likely to have problems than others.
    frailty = rng.gamma(1.6, 1 / 1.6, customers)
    frailty /= frailty.sum()
    rates = np.array([r.rate for r in c.REASONS])
    problems = rng.poisson(rates.sum() * customers)
    reason = rng.choice(len(c.REASONS), problems, p=rates / rates.sum())
    customer = rng.choice(customers, problems, p=frailty)
    day = rng.choice(len(days), problems, p=_day_weights(days))
    team_noise = rng.normal(0, 0.05, c.TEAMS)
    pilot = np.isin(np.arange(1, c.TEAMS + 1), c.PILOT_TEAMS)
    pilot_from = np.datetime64(c.PILOT_START).astype("datetime64[s]").astype(np.int64)

    unresolved = np.array([r.unresolved for r in c.REASONS])
    minutes = np.array([r.minutes for r in c.REASONS])
    channels = np.array(list(c.CHANNELS))
    parts = []
    problem = np.arange(problems)
    stamp = day_ns[day] + _times(rng, problems)
    for attempt in range(1, 9):
        n = len(problem)
        if n == 0:
            break
        team = rng.integers(0, c.TEAMS, n)
        in_pilot = pilot[team] & (stamp >= pilot_from)
        p_open = unresolved[reason] * np.exp(team_noise[team])
        p_open = np.where(in_pilot, p_open * c.PILOT_REPEAT_EFFECT, p_open)
        still_open = rng.random(n) < p_open
        mean_minutes = minutes[reason] * np.where(in_pilot, c.PILOT_TIME_EFFECT, 1.0)
        handle = mean_minutes * rng.lognormal(-0.125, 0.5, n)
        weights = list(c.CHANNELS.values())
        if attempt > 1:
            weights = [c.REPEAT_PHONE, 0.04, 0.06]
        parts.append(
            pd.DataFrame(
                {
                    "problem": problem,
                    "attempt": attempt,
                    "customer": customer,
                    "reason": reason,
                    "stamp": stamp,
                    "team": team + 1,
                    "channel": channels[rng.choice(3, n, p=weights)],
                    "minutes": handle.round(2),
                    # Advisers tick "resolved" when the call ends, not when the problem does.
                    "marked_resolved": rng.random(n) < np.where(still_open, 0.81, 0.96),
                }
            )
        )
        back = still_open & (rng.random(n) < c.RETURN_RATE)
        wait = rng.exponential(c.RETURN_DAYS * 86400, n) + 3600
        later = stamp + wait.astype(np.int64)
        # Lands on the next open day. A new time of day if that isn't the day it fell on.
        midnight = later - later % 86400
        index = np.searchsorted(day_ns, midnight)
        back &= index < len(day_ns)
        index = np.minimum(index, len(day_ns) - 1)
        second = np.where(day_ns[index] == midnight, later % 86400, 0)
        inside = (second >= c.OPEN_HOUR * 3600) & (second < c.CLOSE_HOUR * 3600)
        fresh = day_ns[index] + _times(rng, n)
        later = np.where(inside, later, fresh)
        back &= later > stamp
        problem, customer, reason = problem[back], customer[back], reason[back]
        stamp = later[back]
    return pd.concat(parts, ignore_index=True)


def export(truth: pd.DataFrame, seed: int = c.SEED) -> pd.DataFrame:
    """The truth as the telephony and case systems would hand it over."""
    rng = np.random.default_rng(seed + 1)
    n = len(truth)
    ids = np.array([r.id for r in c.REASONS])
    code = ids[truth["reason"].to_numpy()].astype(object)

    # Miscoding: a sibling from the same family, or a code that says nothing.
    roll = rng.random(n)
    vague_rate = np.where(truth["attempt"] > 1, 0.27, 0.07)
    vague = roll < vague_rate
    code[vague] = rng.choice(c.VAGUE, vague.sum(), p=[0.7, 0.3])
    sibling = (roll >= vague_rate) & (roll < vague_rate + 0.07)
    families: dict[str, list[str]] = {}
    for r in c.REASONS:
        families.setdefault(r.family, []).append(r.id)
    for family, members in families.items():
        here = sibling & np.isin(code, members)
        code[here] = rng.choice(families[family], here.sum())
    for good, spellings in _VARIANTS.items():
        here = code == good
        code[here] = rng.choice(spellings, here.sum())

    raw = pd.DataFrame(
        {
            "contact_id": [f"C{i:07d}" for i in rng.permutation(n)],
            "customer_id": [f"FW{i:06d}" for i in truth["customer"]],
            "started_at": pd.to_datetime(truth["stamp"], unit="s"),
            "channel": truth["channel"].to_numpy(),
            "team": truth["team"].to_numpy(),
            "reason_code": code,
            "handle_minutes": truth["minutes"].to_numpy(),
            "marked_resolved": truth["marked_resolved"].to_numpy(),
            "problem": truth["problem"].to_numpy(),  # truth: dropped by cleaning
        }
    )
    anonymous = rng.random(n) < 0.045  # hung up on security questions, or never asked
    raw.loc[anonymous, "customer_id"] = None
    stuck = rng.random(n) < 0.004  # wrap-up left open overnight
    raw.loc[stuck, "handle_minutes"] = rng.uniform(400, 960, stuck.sum()).round(2)
    clock = rng.random(n) < 0.003
    raw.loc[clock, "handle_minutes"] *= -1
    raw.loc[rng.random(n) < 0.01, "channel"] = "Phone "
    doubles = raw.sample(frac=0.012, random_state=seed)
    raw = pd.concat([raw, doubles], ignore_index=True)
    return raw.sample(frac=1, random_state=seed).reset_index(drop=True)


def pilot_end_of_follow_up(window_days: int) -> pd.Timestamp:
    """Later first contacts haven't had time to come back, so the pilot can't count them."""
    return pd.Timestamp(c.YEAR_END - timedelta(days=window_days))
