"""Reads the contractor's files and gets to one valid answer per home per year, with a log."""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

import pandas as pd

from .world import YEARS, repair_state

SCORES = {
    "very satisfied": 5,
    "fairly satisfied": 4,
    "neither satisfied nor dissatisfied": 3,
    "neither": 3,
    "fairly dissatisfied": 2,
    "very dissatisfied": 1,
} | {str(n): n for n in range(1, 6)}


class SurveyDataError(ValueError):
    """The files cannot be trusted enough to go on."""


@dataclass
class Cleaned:
    homes: pd.DataFrame  # one row per home and year, with its repair history that year
    answers: pd.DataFrame  # one row per valid response, joined to the home
    invitations: pd.DataFrame
    log: pd.DataFrame


def parse_score(text: object) -> int | None:
    """Reads the five allowed answers, however they were typed. Anything else is not an answer."""
    if not isinstance(text, str):
        return None
    return SCORES.get(re.sub(r"\s+", " ", text).strip().lower())


def parse_day(text: pd.Series) -> pd.Series:
    """Two layouts are used. Slashes mean day first; dashes mean year first. Nothing is guessed."""
    slashed = text.str.contains("/", regex=False)
    iso = pd.to_datetime(text.where(~slashed), format="%Y-%m-%d", errors="coerce")
    return iso.fillna(pd.to_datetime(text.where(slashed), format="%d/%m/%Y", errors="coerce"))


def year_of(day: pd.Series) -> pd.Series:
    start = day.dt.year - (day.dt.month < 4)
    return start.astype("Int64").astype(str) + "-" + ((start + 1) % 100).astype(str).str.zfill(2)


def load(folder: Path) -> Cleaned:
    homes = pd.read_csv(folder / "homes.csv")
    repairs = pd.read_csv(folder / "repairs.csv", parse_dates=["raised", "completed"])
    invitations = pd.read_csv(folder / "invitations.csv", parse_dates=["sent"])
    raw = pd.read_csv(folder / "responses.csv", dtype=str, keep_default_na=False)
    if homes["home_id"].duplicated().any():
        raise SurveyDataError("The register lists a home twice, so weights would be wrong.")

    log = [("received", len(raw))]
    data = raw.assign(
        home_id=raw["home_id"].str.strip().str.upper(),
        score=raw["tp01_overall"].map(parse_score),
        answered_on=parse_day(raw["answered_on"]),
    )

    def keep(frame: pd.DataFrame, good: pd.Series, reason: str) -> pd.DataFrame:
        log.append((reason, -int((~good).sum())))
        return frame[good]

    data = keep(data, data["answered_on"].notna(), "unreadable date")
    data = keep(data, data["home_id"].isin(homes["home_id"]), "not on the register")
    data = keep(data, data["score"].notna(), "no usable answer")
    exact = data.duplicated(["home_id", "answered_on", "score", "mode"], keep="first")
    data = keep(data, ~exact, "sent twice")
    data = data.assign(year=year_of(data["answered_on"]))
    data = _place_in_survey_year(data, invitations)
    data = keep(data, data["invited"], "never invited that way")
    # The regulator allows one answer per household. The first one counts, whatever it says.
    data = data.sort_values(["answered_on", "response_id"])
    data = keep(data, ~data.duplicated(["home_id", "year"]), "second person at the address")
    log.append(("used", len(data)))
    if sum(n for _, n in log[:-1]) != len(data):
        raise SurveyDataError("The cleaning log does not add up.")

    by_year = pd.concat(
        homes.assign(year=year, repair_state=repair_state(homes, repairs, year)) for year in YEARS
    )
    answers = data[["home_id", "year", "mode", "in_trial", "answered_on", "score"]].merge(
        by_year, on=["home_id", "year"], validate="one_to_one"
    )
    answers["satisfied"] = (answers["score"] >= 4).astype(int)
    answers["in_trial"] = answers["in_trial"].astype(bool)
    return Cleaned(
        by_year.reset_index(drop=True),
        answers,
        invitations,
        pd.DataFrame(log, columns=["step", "responses"]),
    )


def _place_in_survey_year(data: pd.DataFrame, invitations: pd.DataFrame) -> pd.DataFrame:
    """A reply in April to an invitation from March belongs to the invitation's year."""
    invited = invitations[["home_id", "mode", "year", "in_trial", "sent"]]
    joined = data.drop(columns="year").merge(invited, on=["home_id", "mode"], how="left")
    gap = (joined["answered_on"] - joined["sent"]).dt.days
    joined["gap"] = gap.where(gap >= 0)
    joined = joined.sort_values("gap", na_position="last").drop_duplicates("response_id")
    return joined.assign(invited=joined["gap"] <= 60)
