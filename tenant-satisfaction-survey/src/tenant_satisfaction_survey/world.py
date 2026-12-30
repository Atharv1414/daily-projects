"""A made-up landlord whose true satisfaction is known, so that every method can be marked.

Calderwick Homes has 14,800 homes. In 2024-25 it surveyed tenants by phone. In 2025-26 it moved
to online forms, but ran the first quarter as a trial: tenants with both an email address and a
phone number were split at random between the two. After that, people with an email address got
the online form and the rest got a call.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
import pandas as pd

YEARS = ("2024-25", "2025-26")
AGE_BANDS = ("16-34", "35-49", "50-64", "65-74", "75+")
NEIGHBOURHOODS = (
    "Alder Row", "Bankfoot", "Canal Side", "Coldharbour", "Dyehouse", "Eastmoor",
    "Fellgate", "Greave Park", "Hollin Bank", "Kiln Lane", "Lowfold", "Mill Green",
    "Netherby", "Orchard End", "Priory", "Ravenscar Rise", "Stocks Hill", "Weir Bridge",
)  # fmt: skip
DAYS = "timedelta64[D]"
REPAIR_STATES = ("none", "on time", "late", "still open")


@dataclass(frozen=True)
class Settings:
    """Everything that shapes the made-up world. The analysis never reads these numbers."""

    seed: int = 20
    homes: int = 14_800
    year_effect: float = -0.02  # on the log-odds scale, before repairs get worse
    online_effect: float = -0.36  # people are less generous to a form than to a person
    unhappy_answer_online: float = 0.30  # and unhappy people are keener to fill one in
    late_share: tuple[float, float] = (0.20, 0.22)
    neighbourhood_spread: float = 0.30
    trial_homes: int = 6_400
    phone_invites: int = 6_200
    age_effect: tuple[float, ...] = (-0.45, -0.25, 0.0, 0.35, 0.55)
    repair_effect: tuple[float, ...] = (0.15, 0.20, -0.65, -1.15)


@dataclass
class World:
    settings: Settings
    register: pd.DataFrame
    repairs: pd.DataFrame
    invitations: pd.DataFrame
    responses: pd.DataFrame
    truth: dict = field(default_factory=dict)


def _expit(x):
    return 1 / (1 + np.exp(-x))


def build(settings: Settings | None = None) -> World:
    s = settings or Settings()
    rng = np.random.default_rng(s.seed)
    register = _register(s, rng)
    repairs = _repairs(s, register, rng)
    world = World(s, register, repairs, pd.DataFrame(), pd.DataFrame())
    invitations, responses, truth_rows = [], [], []
    lean = rng.normal(0, s.neighbourhood_spread, len(NEIGHBOURHOODS))
    for index, year in enumerate(YEARS):
        states = repair_state(register, repairs, year)
        logit = _logit(s, register, states, lean, index)
        # One draw per home decides both answers, so nobody is happier online than on the phone.
        draw = rng.random(len(register))
        phone_yes = draw < _expit(logit)
        online_yes = draw < _expit(logit + s.online_effect)
        invited = _invite(s, register, year, rng)
        invitations.append(invited)
        responses.append(_answers(s, register, invited, phone_yes, online_yes, draw, rng))
        truth_rows.append(
            pd.DataFrame(
                {"year": year, "neighbourhood": register["neighbourhood"], "satisfied": phone_yes}
            )
        )
    world.invitations = pd.concat(invitations, ignore_index=True)
    world.responses = pd.concat(responses, ignore_index=True)
    truth = pd.concat(truth_rows)
    by_year = truth.groupby("year")["satisfied"].mean()
    world.truth = {
        "by_year": by_year.to_dict(),
        "change": float(by_year[YEARS[1]] - by_year[YEARS[0]]),
        "by_neighbourhood": truth.groupby(["year", "neighbourhood"])["satisfied"].mean(),
    }
    return world


def _register(s: Settings, rng: np.random.Generator) -> pd.DataFrame:
    n = s.homes
    sizes = rng.dirichlet(np.full(len(NEIGHBOURHOODS), 6.0))
    neighbourhood = rng.choice(len(NEIGHBOURHOODS), n, p=sizes)
    sheltered = rng.random(n) < 0.17
    age = np.where(
        sheltered,
        rng.choice(5, n, p=[0, 0, 0.15, 0.40, 0.45]),
        rng.choice(5, n, p=[0.22, 0.30, 0.29, 0.12, 0.07]),
    )
    kind = np.where(
        sheltered,
        rng.choice(3, n, p=[0.6, 0.0, 0.4]),
        rng.choice(3, n, p=[0.42, 0.54, 0.04]),
    )
    has_email = rng.random(n) < np.array([0.93, 0.90, 0.80, 0.58, 0.33])[age]
    return pd.DataFrame(
        {
            "home_id": [f"CH{i:06d}" for i in rng.permutation(np.arange(100_000, 100_000 + n))],
            "neighbourhood": np.array(NEIGHBOURHOODS)[neighbourhood],
            "tenure": np.where(sheltered, "sheltered", "general needs"),
            "home_type": np.array(["flat", "house", "bungalow"])[kind],
            "age_band": np.array(AGE_BANDS)[age],
            "has_email": has_email,
        }
    )


def _repairs(s: Settings, register: pd.DataFrame, rng: np.random.Generator) -> pd.DataFrame:
    """Two years of repair orders. Lateness clusters by neighbourhood and is worse in year two."""
    slow = dict(zip(NEIGHBOURHOODS, rng.normal(0, 0.45, len(NEIGHBOURHOODS)), strict=True))
    parts = []
    for index, year in enumerate(YEARS):
        start = np.datetime64(f"{year[:4]}-04-01")
        orders = rng.poisson(rng.gamma(1.6, 1.8, len(register)))
        home = np.repeat(np.arange(len(register)), orders)
        raised = start + rng.integers(0, 365, len(home)).astype(DAYS)
        emergency = rng.random(len(home)) < 0.22
        target = np.where(emergency, 1, 28)
        base = np.log(s.late_share[index] / (1 - s.late_share[index]))
        lean = register["neighbourhood"].map(slow).to_numpy()[home]
        late = rng.random(len(home)) < _expit(base + lean)
        days = np.where(
            late,
            target + 1 + rng.exponential(38, len(home)).astype(int),
            np.floor(rng.random(len(home)) * (target + 1)).astype(int),
        )
        parts.append(
            pd.DataFrame(
                {
                    "home_id": register["home_id"].to_numpy()[home],
                    "raised": raised,
                    "target_days": target,
                    "completed": raised + days.astype(DAYS),
                }
            )
        )
    repairs = pd.concat(parts, ignore_index=True)
    extract_day = np.datetime64("2026-04-01")
    repairs.loc[repairs["completed"] > extract_day, "completed"] = pd.NaT
    return repairs


def repair_state(register: pd.DataFrame, repairs: pd.DataFrame, year: str) -> pd.Series:
    """What a tenant's repairs looked like halfway through the year (30 September).

    The worst thing that happened in the six months before counts: an order still open past its
    target, then one finished late, then one finished on time.
    """
    day = pd.Timestamp(f"{year[:4]}-09-30")
    window = repairs[
        (repairs["raised"] <= day) & (repairs["raised"] > day - pd.Timedelta(days=183))
    ]
    due = window["raised"] + pd.to_timedelta(window["target_days"], unit="D")
    done = window["completed"].where(window["completed"] <= day)
    level = np.select([done.isna() & (due < day), done > due, done.notna()], [3, 2, 1], default=0)
    worst = pd.Series(level, index=window["home_id"]).groupby(level=0).max()
    codes = register["home_id"].map(worst).fillna(0).astype(int)
    return pd.Series(np.array(REPAIR_STATES)[codes], index=register.index, name="repair_state")


def _logit(s, register, states, lean, index):
    place = pd.Categorical(register["neighbourhood"], NEIGHBOURHOODS).codes
    age = pd.Categorical(register["age_band"], AGE_BANDS).codes
    state = pd.Categorical(states, REPAIR_STATES).codes
    return (
        1.02
        + s.year_effect * index
        + lean[place]
        + np.array(s.age_effect)[age]
        + np.array(s.repair_effect)[state]
        + 0.20 * (register["tenure"] == "sheltered").to_numpy()
        - 0.18 * (register["home_type"] == "flat").to_numpy()
    )


def _invite(s: Settings, register: pd.DataFrame, year: str, rng: np.random.Generator):
    if year == YEARS[0]:
        rows = rng.choice(len(register), s.phone_invites, replace=False)
        mode, trial = np.full(len(rows), "phone"), np.zeros(len(rows), bool)
    else:
        order = rng.permutation(np.flatnonzero(register["has_email"]))
        chosen, rest = order[: s.trial_homes], order[s.trial_homes :]
        offline = np.flatnonzero(~register["has_email"])
        rows = np.concatenate([chosen, rest, offline])
        coin = rng.permutation(np.arange(len(chosen)) % 2 == 0)
        mode = np.concatenate(
            [
                np.where(coin, "phone", "online"),
                np.full(len(rest), "online"),
                np.full(len(offline), "phone"),
            ]
        )
        trial = np.arange(len(rows)) < len(chosen)
    first = np.datetime64(f"{year[:4]}-04-01")
    span = np.where(trial, 91, 364)
    offset = np.where(trial, 0, 91 if year == YEARS[1] else 0)
    sent = first + (offset + (rng.random(len(rows)) * (span - offset)).astype(int)).astype(DAYS)
    return pd.DataFrame(
        {
            "home_id": register["home_id"].to_numpy()[rows],
            "year": year,
            "mode": mode,
            "in_trial": trial,
            "sent": sent,
            "row": rows,
        }
    )


def _answers(s, register, invited, phone_yes, online_yes, draw, rng):
    rows = invited["row"].to_numpy()
    online = (invited["mode"] == "online").to_numpy()
    age = pd.Categorical(register["age_band"], AGE_BANDS).codes[rows]
    satisfied = np.where(online, online_yes[rows], phone_yes[rows])
    phone_rate = np.array([-1.35, -1.05, -0.70, -0.30, -0.25])[age]
    online_rate = np.array([-1.30, -1.10, -0.95, -0.90, -1.20])[age]
    keen = np.where(online, online_rate + s.unhappy_answer_online * ~satisfied, phone_rate)
    answered = rng.random(len(rows)) < _expit(keen)
    strength = rng.random(len(rows))
    score = np.where(
        satisfied,
        np.where(strength < 0.42, 5, 4),
        np.select([strength < 0.40, strength < 0.72], [3, 2], default=1),
    )
    out = invited.assign(score=score)[answered].copy()
    out["answered_on"] = out["sent"] + pd.to_timedelta(rng.integers(0, 12, len(out)), unit="D")
    return out.drop(columns=["row", "sent"])
