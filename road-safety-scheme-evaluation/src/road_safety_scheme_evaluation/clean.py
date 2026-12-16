"""Loads the raw exports and turns them into one row per site and year, with a log of every fix."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.spatial import cKDTree

from .config import EAST, NORTH, SNAP_METRES, YEARS

SEVERITY_ORDER = {"Slight": 0, "Serious": 1, "Fatal": 2}
SEVERITY_NAME = {rank: name for name, rank in SEVERITY_ORDER.items()}


class DataError(ValueError):
    """The input cannot be used, however much it is cleaned."""


@dataclass
class Log:
    """What was changed or dropped, and how many rows each step touched."""

    steps: list[tuple[str, str, int]] = field(default_factory=list)

    def add(self, table: str, step: str, rows: int) -> None:
        self.steps.append((table, step, int(rows)))

    def frame(self) -> pd.DataFrame:
        return pd.DataFrame(self.steps, columns=["table", "step", "rows"])


@dataclass
class Clean:
    sites: pd.DataFrame
    schemes: pd.DataFrame
    collisions: pd.DataFrame
    panel: pd.DataFrame
    log: Log


def require(frame: pd.DataFrame, columns: set[str], name: str) -> pd.DataFrame:
    missing = columns - set(frame.columns)
    if missing:
        raise DataError(f"{name} has no column {', '.join(sorted(missing))}")
    return frame


def parse_dates(text: pd.Series) -> pd.Series:
    """Reads both 2018-03-05 and 05/03/2018. Anything else becomes missing, never a guess."""
    iso = pd.to_datetime(text, format="%Y-%m-%d", errors="coerce")
    british = pd.to_datetime(text, format="%d/%m/%Y", errors="coerce")
    return iso.fillna(british)


def clean_collisions(raw: pd.DataFrame, casualties: pd.DataFrame, log: Log) -> pd.DataFrame:
    need = {"collision_ref", "date", "easting", "northing", "severity", "received_at"}
    out = require(raw, need, "collisions").copy()
    log.add("collisions", "read", len(out))

    out["received_at"] = pd.to_datetime(out["received_at"])
    out = out.sort_values(["received_at", "collision_ref"], kind="stable")
    # The latest copy has the revised severity but may have lost its date, so take that from any.
    out["date"] = parse_dates(out["date"])
    out["date"] = out["date"].fillna(out.groupby("collision_ref")["date"].transform("first"))
    copies = len(out)
    out = out.drop_duplicates("collision_ref", keep="last")
    log.add("collisions", "re-sent report replaced by the latest copy", copies - len(out))

    lost = out["date"].isna()
    log.add("collisions", "dropped: no readable date", lost.sum())
    out = out[~lost]
    out = out.assign(year=out["date"].dt.year)
    outside = ~out["year"].isin(YEARS)
    log.add("collisions", "dropped: outside the study years", outside.sum())
    out = out[~outside]

    out["severity"] = out["severity"].str.strip().str.capitalize()
    unknown = set(out["severity"]) - set(SEVERITY_ORDER)
    if unknown:
        raise DataError(f"unknown severity: {', '.join(sorted(map(str, unknown)))}")
    require(casualties, {"collision_ref", "casualty_severity"}, "casualties")
    ranks = casualties["casualty_severity"].map(SEVERITY_ORDER)
    worst = ranks.groupby(casualties["collision_ref"]).max()
    recorded = out["severity"].map(SEVERITY_ORDER).astype(int)
    expected = out["collision_ref"].map(worst).fillna(recorded).astype(int)
    log.add("collisions", "severity raised to the worst casualty", (expected > recorded).sum())
    out["severity"] = np.maximum(expected, recorded).map(SEVERITY_NAME)

    swapped = out["easting"].between(*NORTH) & out["northing"].between(*EAST)
    out.loc[swapped, ["easting", "northing"]] = out.loc[swapped, ["northing", "easting"]].to_numpy()
    log.add("collisions", "easting and northing swapped back", swapped.sum())
    lost = out[["easting", "northing"]].isna().any(axis=1)
    log.add("collisions", "dropped: no coordinates", lost.sum())
    return out[~lost].reset_index(drop=True)


def snap(collisions: pd.DataFrame, sites: pd.DataFrame, log: Log) -> pd.DataFrame:
    """Gives each collision its nearest site, if one is close enough."""
    tree = cKDTree(sites[["easting", "northing"]].to_numpy(float))
    points = collisions[["easting", "northing"]].to_numpy(float)
    distance, nearest = tree.query(points, distance_upper_bound=SNAP_METRES)
    found = np.isfinite(distance)
    log.add("collisions", f"set aside: no site within {SNAP_METRES:.0f} m", (~found).sum())
    log.add("collisions", "matched to a site", found.sum())
    out = collisions[found].copy()
    out["site_id"] = sites["site_id"].to_numpy()[nearest[found]]
    return out


def clean_traffic(raw: pd.DataFrame, sites: pd.DataFrame, log: Log) -> pd.DataFrame:
    """Repairs slipped decimal points, then fills gaps from the site's own other years."""
    out = require(raw, {"site_id", "year", "major_flow", "minor_flow"}, "traffic").copy()
    log.add("traffic", "read", len(out))
    unknown = ~out["site_id"].isin(sites["site_id"])
    if unknown.any():
        raise DataError(f"{unknown.sum()} traffic rows are for sites that do not exist")
    typical = out.groupby("site_id")["major_flow"].transform("median")
    slipped = out["major_flow"] > 5 * typical
    out.loc[slipped, "major_flow"] /= 10
    log.add("traffic", "ten times too high, divided by ten", slipped.sum())

    gap = out["major_flow"].isna()
    # The site's usual level, moved by the county's pattern for that year.
    typical = out.groupby("site_id")["major_flow"].transform("median")
    pattern = (out["major_flow"] / typical).groupby(out["year"]).median()
    pattern = pattern.fillna(1.0)  # A year nobody counted: assume the usual level.
    out["major_flow"] = out["major_flow"].fillna(typical * out["year"].map(pattern))
    log.add("traffic", "missing count estimated from the site's other years", gap.sum())
    if out["major_flow"].isna().any():
        raise DataError("a site has no traffic count in any year")
    return out


def build_panel(
    sites: pd.DataFrame, traffic: pd.DataFrame, schemes: pd.DataFrame, matched: pd.DataFrame
) -> pd.DataFrame:
    """One row per site and year. The phase says whether a scheme was not there yet (before),
    being built (works) or finished (after). Sites that never got one are 'none'."""
    panel = traffic.merge(sites, on="site_id", validate="many_to_one")
    counts = matched.groupby(["site_id", "year"]).size().rename("collisions")
    bad = matched[matched["severity"] != "Slight"]
    ksi = bad.groupby(["site_id", "year"]).size().rename("ksi")
    panel = panel.join(counts, on=["site_id", "year"]).join(ksi, on=["site_id", "year"])
    panel[["collisions", "ksi"]] = panel[["collisions", "ksi"]].fillna(0).astype(int)
    panel = panel.merge(schemes[["site_id", "scheme", "works_year"]], on="site_id", how="left")
    works = panel["works_year"]
    panel["phase"] = np.select(
        [works.isna(), panel["year"] < works, panel["year"] == works],
        ["none", "before", "works"],
        "after",
    )
    return panel.sort_values(["site_id", "year"], ignore_index=True)


def load(folder: Path) -> Clean:
    names = ("sites", "traffic", "schemes", "collisions", "casualties")
    missing = [n for n in names if not (folder / f"{n}.csv").exists()]
    if missing:
        raise DataError(f"{folder} has no {', '.join(missing)}: run 'road-safety generate' first")
    raw = {n: pd.read_csv(folder / f"{n}.csv") for n in names}
    log = Log()
    if raw["schemes"]["site_id"].duplicated().any():
        raise DataError("a site has two schemes, so their effects cannot be told apart")
    collisions = clean_collisions(raw["collisions"], raw["casualties"], log)
    matched = snap(collisions, raw["sites"], log)
    traffic = clean_traffic(raw["traffic"], raw["sites"], log)
    panel = build_panel(raw["sites"], traffic, raw["schemes"], matched)
    return Clean(raw["sites"], raw["schemes"], matched, panel, log)
