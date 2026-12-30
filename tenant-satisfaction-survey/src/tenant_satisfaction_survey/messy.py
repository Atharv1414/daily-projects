"""Writes the files a survey contractor would really send: right on the whole, wrong in places."""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

from .world import World

LABELS = {
    5: ["Very satisfied", "very satisfied", "Very Satisfied ", "5"],
    4: ["Fairly satisfied", "fairly satisfied", "Fairly  satisfied", "4"],
    3: ["Neither satisfied nor dissatisfied", "Neither", "3"],
    2: ["Fairly dissatisfied", "fairly dissatisfied", "2"],
    1: ["Very dissatisfied", "VERY DISSATISFIED", "1"],
}


def export(world: World, folder: Path) -> dict[str, int]:
    """Saves the four files and returns how many faults of each kind were planted."""
    folder.mkdir(parents=True, exist_ok=True)
    rng = np.random.default_rng(world.settings.seed + 1)
    world.register.to_csv(folder / "homes.csv", index=False)
    world.repairs.to_csv(folder / "repairs.csv", index=False)
    world.invitations.drop(columns="row").to_csv(folder / "invitations.csv", index=False)

    good = world.responses.reset_index(drop=True)
    raw = pd.DataFrame(
        {
            "home_id": good["home_id"],
            "mode": good["mode"],
            "answered_on": good["answered_on"].dt.strftime("%Y-%m-%d"),
            "tp01_overall": [rng.choice(LABELS[x], p=_mix(len(LABELS[x]))) for x in good["score"]],
        }
    )
    british = rng.random(len(raw)) < 0.15
    raw.loc[british, "answered_on"] = good.loc[british, "answered_on"].dt.strftime("%d/%m/%Y")
    padded = rng.random(len(raw)) < 0.02
    raw.loc[padded, "home_id"] = " " + raw.loc[padded, "home_id"].str.lower()

    def some(n):
        return raw.iloc[rng.choice(len(raw), n, replace=False)].copy()

    # A second person at the same address, a few days later and not always in agreement.
    second = some(140)
    days = pd.to_datetime(second["answered_on"], format="mixed", dayfirst=False, errors="coerce")
    second = second[days.notna() & (days.dt.day > 12)].copy()
    later = pd.to_datetime(second["answered_on"], format="mixed") + pd.Timedelta(days=9)
    second["answered_on"] = later.dt.strftime("%Y-%m-%d")
    second["tp01_overall"] = rng.choice(["Very satisfied", "Very dissatisfied"], len(second))
    resent = some(90)
    blank = some(60).assign(tp01_overall=rng.choice(["", "Prefer not to say", "9"], 60))
    moved = some(35)
    moved["home_id"] = [f"CH{x:06d}" for x in rng.integers(900_000, 999_999, 35)]
    test = some(8).assign(home_id="TEST", tp01_overall="Very satisfied")
    # Blanks replace nothing: they are homes that answered other questions but not this one.
    unused = world.invitations.loc[~world.invitations["home_id"].isin(good["home_id"])]
    picked = unused.iloc[rng.choice(len(unused), 60, replace=False)]
    blank["home_id"], blank["mode"] = picked["home_id"].to_numpy(), picked["mode"].to_numpy()
    blank["answered_on"] = (
        picked["sent"] + pd.Timedelta(days=3)
    ).dt.strftime("%Y-%m-%d").to_numpy()  # fmt: skip

    dirty = pd.concat([raw, second, resent, blank, moved, test], ignore_index=True)
    dirty = dirty.sample(frac=1, random_state=world.settings.seed).reset_index(drop=True)
    dirty.insert(0, "response_id", np.arange(1, len(dirty) + 1))
    dirty.to_csv(folder / "responses.csv", index=False)
    return {
        "second person at the address": len(second),
        "sent twice": len(resent),
        "no usable answer": len(blank),
        "not on the register": len(moved) + len(test),
    }


def _mix(n: int) -> list[float]:
    rest = 0.12 / (n - 1)
    return [0.88, *[rest] * (n - 1)]
