import numpy as np
import pandas as pd
import pytest

from road_safety_scheme_evaluation.clean import (
    DataError,
    Log,
    clean_collisions,
    clean_traffic,
    load,
    parse_dates,
    snap,
)
from road_safety_scheme_evaluation.config import YEARS


def rows(log: Log, step: str) -> int:
    return next(n for _, name, n in log.steps if name.startswith(step))


def test_both_date_styles_are_read_and_nothing_is_guessed():
    out = parse_dates(pd.Series(["2018-03-05", "05/03/2018", "", "2018-13-01", "31/02/2018"]))
    assert out[0] == out[1] == pd.Timestamp("2018-03-05")
    assert out[2:].isna().all()


def test_the_latest_copy_wins_but_keeps_the_date_of_an_earlier_one(reports, casualties):
    log = Log()
    out = clean_collisions(reports, casualties, log).set_index("collision_ref")
    assert out.loc["a", "severity"] == "Serious"
    assert out.loc["a", "date"] == pd.Timestamp("2018-03-05")
    assert rows(log, "re-sent") == 1


def test_severity_follows_the_worst_casualty_and_coordinates_are_swapped_back(reports, casualties):
    log = Log()
    out = clean_collisions(reports, casualties, log).set_index("collision_ref")
    assert out.loc["b", "severity"] == "Fatal"
    assert tuple(out.loc["b", ["easting", "northing"]]) == (410_000, 260_000)
    assert "c" not in out.index
    assert rows(log, "dropped: no coordinates") == 1


def test_an_unknown_severity_stops_the_run(reports, casualties):
    reports.loc[0, "severity"] = "Bad"
    reports.loc[2, "severity"] = "Bad"
    with pytest.raises(DataError, match="Bad"):
        clean_collisions(reports, casualties, Log())


def test_a_missing_column_is_named(reports, casualties):
    with pytest.raises(DataError, match="northing"):
        clean_collisions(reports.drop(columns="northing"), casualties, Log())


def test_collisions_snap_to_the_nearest_site_within_reach():
    sites = pd.DataFrame(
        {"site_id": ["x", "y"], "easting": [400_000, 400_100], "northing": [250_000, 250_000]}
    )
    points = pd.DataFrame(
        {"easting": [400_040.0, 400_070.0, 400_050.0], "northing": [250_000.0, 250_000.0, 250_500]}
    )
    assert snap(points, sites, Log())["site_id"].tolist() == ["x", "y"]


def traffic(flows: list[float]) -> tuple[pd.DataFrame, pd.DataFrame]:
    frame = pd.DataFrame(
        {"site_id": "x", "year": YEARS[: len(flows)], "major_flow": flows, "minor_flow": 100.0}
    )
    return frame, pd.DataFrame({"site_id": ["x"]})


def test_a_slipped_decimal_point_is_repaired_and_a_gap_is_filled():
    out = clean_traffic(*traffic([5_000, 50_000, np.nan, 5_000]), Log())
    assert out["major_flow"].tolist() == pytest.approx([5_000] * 3 + [5_000], nan_ok=False)


def test_a_site_that_was_never_counted_stops_the_run():
    with pytest.raises(DataError, match="no traffic count"):
        clean_traffic(*traffic([np.nan, np.nan]), Log())


def test_traffic_for_an_unknown_site_stops_the_run():
    frame, _ = traffic([5_000])
    with pytest.raises(DataError, match="do not exist"):
        clean_traffic(frame, pd.DataFrame({"site_id": ["y"]}), Log())


def test_loading_says_which_files_are_missing(tmp_path):
    with pytest.raises(DataError, match="sites, traffic, schemes"):
        load(tmp_path)


def test_almost_every_collision_gets_back_to_its_own_site(raw, data):
    truth = raw[1]
    found = data.panel.pivot(index="site_id", columns="year", values="collisions")
    real = pd.DataFrame(truth.counts, index=truth.sites["site_id"], columns=YEARS)
    assert found.to_numpy().sum() / real.to_numpy().sum() == pytest.approx(1, abs=0.02)
    assert (found - real.loc[found.index]).abs().to_numpy().mean() < 0.03


def test_every_raw_row_is_accounted_for(raw, data):
    log = {step: n for table, step, n in data.log.steps if table == "collisions"}
    gone = sum(n for step, n in log.items() if step.startswith(("dropped", "set aside", "re-sent")))
    assert log["read"] - gone == log["matched to a site"] == len(data.collisions)


def test_the_panel_has_one_row_per_site_and_year_with_the_right_phase(data):
    panel = data.panel
    assert not panel.duplicated(["site_id", "year"]).any()
    assert len(panel) == len(data.sites) * len(YEARS)
    treated = panel[panel["scheme"].notna()]
    assert (treated.loc[treated["phase"] == "before", "year"] < treated["works_year"].min()).any()
    assert (treated.loc[treated["phase"] == "after", "year"] > 2019).all()
    assert (panel["ksi"] <= panel["collisions"]).all()
