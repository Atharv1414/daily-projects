import shutil

import pandas as pd
import pytest

from tenant_satisfaction_survey.clean import SurveyDataError, load, parse_day, parse_score, year_of
from tenant_satisfaction_survey.world import repair_state


@pytest.mark.parametrize(
    ("text", "score"),
    [
        ("Very satisfied", 5), (" fairly  SATISFIED ", 4), ("Neither", 3), ("1", 1),
        ("", None), ("9", None), ("Prefer not to say", None), (None, None), ("satisfied", None),
    ],
)  # fmt: skip
def test_only_the_five_allowed_answers_count(text, score):
    assert parse_score(text) == score


def test_dates_in_two_layouts_and_nothing_guessed():
    days = parse_day(pd.Series(["2025-05-03", "03/05/2025", "31/02/2025", "May 3"]))
    assert list(days[:2]) == [pd.Timestamp("2025-05-03")] * 2
    assert days[2:].isna().all()


def test_the_year_turns_in_april():
    days = pd.to_datetime(pd.Series(["2025-03-31", "2025-04-01"]))
    assert list(year_of(days)) == ["2024-25", "2025-26"]


def test_every_planted_fault_is_found_and_nothing_else_is_lost(survey):
    log = survey.data.log.set_index("step")["responses"]
    for reason, count in survey.planted.items():
        assert log[reason] == -count
    assert log["used"] == len(survey.world.responses)


def test_cleaned_answers_match_what_was_really_said(survey):
    said = survey.world.responses.set_index(["home_id", "year"])["score"]
    read = survey.data.answers.set_index(["home_id", "year"])["score"]
    assert (said.sort_index() == read.sort_index()).all()


def test_one_answer_per_home_per_year(survey):
    assert not survey.data.answers.duplicated(["home_id", "year"]).any()


def test_a_register_with_a_repeated_home_is_refused(survey, tmp_path):
    shutil.copytree(survey.folder, tmp_path / "bad")
    homes = pd.read_csv(tmp_path / "bad" / "homes.csv")
    pd.concat([homes, homes.head(1)]).to_csv(tmp_path / "bad" / "homes.csv", index=False)
    with pytest.raises(SurveyDataError, match="twice"):
        load(tmp_path / "bad")


def test_the_worst_recent_repair_counts():
    homes = pd.DataFrame({"home_id": list("abcde")})
    rows = [
        ("a", "2025-08-01", 28, "2025-08-10"),  # on time
        ("b", "2025-08-01", 28, "2025-08-10"),
        ("b", "2025-08-01", 28, "2025-09-20"),  # late beats on time
        ("c", "2025-08-01", 28, "2025-12-01"),  # still open on 30 September
        ("d", "2025-01-01", 28, "2025-06-01"),  # too long ago
        ("e", "2025-09-25", 28, "2025-10-05"),  # open, but not yet due
    ]
    repairs = pd.DataFrame(rows, columns=["home_id", "raised", "target_days", "completed"])
    repairs[["raised", "completed"]] = repairs[["raised", "completed"]].apply(pd.to_datetime)
    states = repair_state(homes, repairs, "2025-26")
    assert list(states) == ["on time", "late", "still open", "none", "none"]
