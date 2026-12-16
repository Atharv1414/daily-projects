"""Makes the county: sites, traffic, schemes, and the messy collision and casualty exports."""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd

from .config import (
    BEFORE_YEARS,
    EAST,
    KINDS,
    NORTH,
    RECORDING_CHANGE,
    SCHEMES,
    YEARS,
    World,
)


@dataclass
class Truth:
    """What really happened. Only the validation step and the tests look at this."""

    sites: pd.DataFrame
    traffic: pd.DataFrame
    counts: np.ndarray
    schemes: pd.DataFrame
    risk: np.ndarray


def make_sites(world: World, rng: np.random.Generator) -> pd.DataFrame:
    n = world.sites
    # A jittered grid keeps sites well apart, so every collision has one clear nearest site.
    columns = int(np.ceil(np.sqrt(n * (EAST[1] - EAST[0]) / (NORTH[1] - NORTH[0]))))
    rows = int(np.ceil(n / columns))
    step_e, step_n = (EAST[1] - EAST[0]) / columns, (NORTH[1] - NORTH[0]) / rows
    cells = rng.permutation(columns * rows)[:n]
    jitter = rng.uniform(0.2, 0.8, size=(n, 2))
    kind = rng.choice(KINDS, size=n, p=(0.42, 0.14, 0.10, 0.34))
    rural = rng.random(n) < np.where(kind == "signal junction", 0.08, 0.42)
    speed = np.where(rural, rng.choice((40, 50, 60), n, p=(0.2, 0.25, 0.55)), 30)
    major = np.exp(rng.normal(np.where(rural, 8.6, 9.1), 0.55))
    minor = np.where(kind == "link", 0.0, major * rng.beta(2, 6, n))
    return pd.DataFrame(
        {
            "site_id": [f"MS{i:05d}" for i in range(1, n + 1)],
            "kind": kind,
            "rural": rural,
            "speed_limit": speed,
            "easting": np.round(EAST[0] + (cells % columns + jitter[:, 0]) * step_e).astype(int),
            "northing": np.round(NORTH[0] + (cells // columns + jitter[:, 1]) * step_n).astype(int),
            "major_flow": np.round(major, -1),
            "minor_flow": np.round(minor, -1),
        }
    )


def true_rate(sites: pd.DataFrame, major: np.ndarray, minor: np.ndarray) -> np.ndarray:
    """Expected collisions in a normal year for an average site of this description."""
    base = sites["kind"].map(
        {"priority junction": 0.05, "signal junction": 0.55, "roundabout": 0.25, "link": -0.10}
    )
    junction = (sites["kind"] != "link").to_numpy()
    side = np.where(junction, 0.30 * np.log(np.maximum(minor, 50) / 2_000), 0.0)
    return np.exp(
        base.to_numpy(float)
        + 0.72 * np.log(major / 8_000)
        + side
        + 0.18 * sites["rural"].to_numpy(float)
        + 0.12 * (sites["speed_limit"].to_numpy() >= 50)
    )


def choose_schemes(
    counts: np.ndarray, sites: pd.DataFrame, world: World, rng: np.random.Generator
) -> pd.DataFrame:
    """The council treats the sites with the most collisions in the last three years.

    That rule is the whole problem: some of those sites are dangerous, and some had bad luck.
    """
    chosen: list[dict[str, object]] = []
    taken: set[int] = set()
    kinds = sites["kind"].to_numpy()
    for wave in world.waves:
        window = [YEARS.index(y) for y in range(wave - BEFORE_YEARS, wave)]
        recent = counts[:, window].sum(axis=1) + rng.uniform(0, 0.9, len(sites))
        order = [int(i) for i in np.argsort(-recent) if int(i) not in taken]
        for i in order[: world.treated_per_wave]:
            options = [s for s in SCHEMES if kinds[i] in s.kinds]
            scheme = options[rng.integers(len(options))]
            taken.add(i)
            chosen.append(
                {
                    "site_id": sites["site_id"].iat[i],
                    "scheme": scheme.name,
                    "works_year": wave,
                    "capital_cost": round(scheme.capital * rng.lognormal(0, 0.18), -2),
                    "yearly_cost": scheme.yearly,
                }
            )
    return pd.DataFrame(chosen)


def simulate(world: World) -> Truth:
    """Yearly collision counts per site, before any of the paperwork goes wrong."""
    rng = np.random.default_rng(world.seed)
    sites = make_sites(world, rng)
    n, years = len(sites), len(YEARS)
    effect = np.array([world.year_effect[y] for y in YEARS])
    wobble = np.exp(rng.normal(0, 0.04, size=(n, years)))
    major = sites["major_flow"].to_numpy()[:, None] * np.sqrt(effect) * wobble
    minor = sites["minor_flow"].to_numpy()[:, None] * np.sqrt(effect) * wobble
    risk = rng.gamma(1 / world.dispersion, world.dispersion, n)
    rate = [true_rate(sites, major[:, j], minor[:, j]) * effect[j] for j in range(years)]
    mean = np.column_stack(rate) * risk[:, None]
    counts = rng.poisson(mean)

    schemes = choose_schemes(counts, sites, world, rng)
    effects = {s.name: s.true_effect for s in SCHEMES}
    position = {s: i for i, s in enumerate(sites["site_id"])}
    for row in schemes.itertuples():
        i = position[row.site_id]
        for j, year in enumerate(YEARS):
            if year >= row.works_year:
                counts[i, j] = rng.poisson(mean[i, j] * effects[row.scheme])
    traffic = pd.DataFrame(
        {
            "site_id": np.repeat(sites["site_id"].to_numpy(), years),
            "year": np.tile(YEARS, n),
            "major_flow": np.round(major.ravel(), -1),
            "minor_flow": np.round(minor.ravel(), -1),
        }
    )
    return Truth(sites, traffic, counts, schemes, risk)


def make_collisions(
    truth: Truth, world: World, rng: np.random.Generator
) -> tuple[pd.DataFrame, pd.DataFrame]:
    site, year = np.nonzero(truth.counts)
    repeat = truth.counts[site, year]
    site, year = np.repeat(site, repeat), np.repeat(year, repeat)
    n, extra = len(site), world.noise_collisions
    total = n + extra
    rural = np.concatenate([truth.sites["rural"].to_numpy()[site], rng.random(extra) < 0.6])

    # GPS scatter around the site, or anywhere at all for collisions away from sites.
    east = truth.sites["easting"].to_numpy()[site] + rng.normal(0, 13, n)
    north = truth.sites["northing"].to_numpy()[site] + rng.normal(0, 13, n)
    east = np.concatenate([east, rng.uniform(*EAST, extra)])
    north = np.concatenate([north, rng.uniform(*NORTH, extra)])
    years = np.concatenate([np.array(YEARS)[year], rng.choice(YEARS, extra)])
    start = pd.to_datetime(pd.Series(years).astype(str) + "-01-01")
    date = start + pd.to_timedelta(rng.integers(0, 365, total), unit="D")

    fatal = rng.random(total) < np.where(rural, 0.022, 0.009)
    serious = ~fatal & (rng.random(total) < np.where(rural, 0.26, 0.19))
    # Before the change, officers judged severity by eye and called about a quarter of serious
    # injuries slight.
    missed = serious & (years < RECORDING_CHANGE) & (rng.random(total) < 0.26)
    severity = np.select([fatal, serious & ~missed], ["Fatal", "Serious"], "Slight")
    collisions = pd.DataFrame(
        {
            "collision_ref": [f"{y}-{i:06d}" for i, y in enumerate(years, start=1)],
            "date": date.dt.strftime("%Y-%m-%d"),
            "easting": np.round(east),
            "northing": np.round(north),
            "severity": severity,
            "received_at": date + pd.to_timedelta(rng.integers(2, 40, total), unit="D"),
        }
    )
    return collisions, make_casualties(collisions, rng)


def make_casualties(collisions: pd.DataFrame, rng: np.random.Generator) -> pd.DataFrame:
    hurt = 1 + rng.poisson(0.32, len(collisions))
    index = np.repeat(np.arange(len(collisions)), hurt)
    first = np.concatenate([[True], index[1:] != index[:-1]])
    users = ("Car occupant", "Pedestrian", "Cyclist", "Motorcyclist", "Other")
    return pd.DataFrame(
        {
            "collision_ref": collisions["collision_ref"].to_numpy()[index],
            "casualty_severity": np.where(
                first, collisions["severity"].to_numpy()[index], "Slight"
            ),
            "road_user": rng.choice(users, len(index), p=(0.56, 0.17, 0.12, 0.11, 0.04)),
        }
    )


def spoil(
    collisions: pd.DataFrame, traffic: pd.DataFrame, rng: np.random.Generator
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Adds the faults a real export has: re-sent reports, swapped coordinates, mixed dates."""
    out = collisions.copy()
    n = len(out)
    swapped = rng.random(n) < 0.015
    out.loc[swapped, ["easting", "northing"]] = out.loc[swapped, ["northing", "easting"]].to_numpy()
    out.loc[rng.random(n) < 0.008, "easting"] = np.nan
    out.loc[(rng.random(n) < 0.05) & (out["severity"] == "Serious"), "severity"] = "Slight"

    again = out.sample(frac=0.03, random_state=int(rng.integers(1 << 31))).copy()
    again["received_at"] += pd.to_timedelta(rng.integers(50, 120, len(again)), unit="D")
    revised = out["collision_ref"].isin(again["collision_ref"]) & (out["severity"] == "Serious")
    out.loc[revised & (rng.random(n) < 0.4), "severity"] = "Slight"
    out = pd.concat([out, again], ignore_index=True)

    british = rng.random(len(out)) < 0.35
    out["date"] = np.where(
        british, pd.to_datetime(out["date"]).dt.strftime("%d/%m/%Y"), out["date"]
    )
    out.loc[rng.random(len(out)) < 0.002, "date"] = ""
    shouted = rng.random(len(out)) < 0.04
    out["severity"] = np.where(shouted, out["severity"].str.upper() + " ", out["severity"])
    out = out.sample(frac=1, random_state=int(rng.integers(1 << 31))).reset_index(drop=True)

    flows = traffic.copy()
    flows["major_flow"] = flows["major_flow"].mask(rng.random(len(flows)) < 0.12)
    flows.loc[rng.random(len(flows)) < 0.004, "major_flow"] *= 10
    return out, flows


def generate(world: World, folder: Path) -> Truth:
    """Writes the raw files, plus the truth in a separate file the analysis does not open."""
    truth = simulate(world)
    rng = np.random.default_rng(world.seed + 1)
    collisions, casualties = make_collisions(truth, world, rng)
    collisions, traffic = spoil(collisions, truth.traffic, rng)
    folder.mkdir(parents=True, exist_ok=True)
    surveyed = truth.sites.drop(columns=["major_flow", "minor_flow"])
    surveyed.to_csv(folder / "sites.csv", index=False)
    traffic.to_csv(folder / "traffic.csv", index=False)
    truth.schemes.to_csv(folder / "schemes.csv", index=False)
    collisions.to_csv(folder / "collisions.csv", index=False)
    casualties.to_csv(folder / "casualties.csv", index=False)
    effects = {s.name: s.true_effect for s in SCHEMES}
    (folder / "truth.json").write_text(json.dumps(effects, indent=2) + "\n")
    return truth
