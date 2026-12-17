"""Pure rules: rubric, outcomes, workflow, calibration maths."""

import pytest
from hypothesis import given
from hypothesis import strategies as st

from saltmarsh_submissions import calibration, rubric, workflow
from saltmarsh_submissions.calibration import Read
from saltmarsh_submissions.errors import InvalidTransition


def test_rubric_total_and_validation():
    assert rubric.total({"voice": 5, "premise": 4, "prose": 3, "fit": 2}) == 14
    problems = rubric.validate_scores({"voice": 6, "premise": 0, "prose": True, "colour": 3})
    fields = {p["field"] for p in problems}
    assert fields == {"voice", "premise", "prose", "fit", "colour"}


@pytest.mark.parametrize(
    ("totals", "status", "consensus", "recommended"),
    [
        ([15], "reading", None, None),
        ([15, 17], "editor", 16.0, True),
        ([12, 13], "editor", 12.5, False),
        ([8, 16], "tiebreak", None, None),
        ([8, 16, 15], "editor", 15.0, True),  # the median, so the 8 can't drag it down
        ([8, 16, 9], "editor", 9.0, False),
    ],
)
def test_after_read(totals, status, consensus, recommended):
    outcome = rubric.after_read(totals, disagreement=5, threshold=14)
    assert (outcome.status, outcome.consensus, outcome.recommended) == (
        status,
        consensus,
        recommended,
    )


def test_workflow_allows_only_listed_moves():
    workflow.check("received", "reading")
    workflow.check("editor", "full_requested")
    for current, target in [
        ("received", "accepted"),
        ("declined", "editor"),
        ("accepted", "withdrawn"),
    ]:
        with pytest.raises(InvalidTransition):
            workflow.check(current, target)


def test_authors_never_see_the_tiebreak():
    assert workflow.author_status("tiebreak") == workflow.author_status("reading")
    assert set(workflow.AUTHOR_VIEW) == set(workflow.STATUSES)


def test_kappa_perfect_chance_and_reversed():
    assert calibration.weighted_kappa([(0, 0), (1, 1), (4, 4), (2, 2)]) == pytest.approx(1.0)
    reversed_pairs = [(0, 4), (4, 0), (1, 3), (3, 1)]
    assert calibration.weighted_kappa(reversed_pairs) < 0
    assert calibration.weighted_kappa([]) is None
    with pytest.raises(ValueError):
        calibration.weighted_kappa([(0, 9)])


def test_leniency_is_estimated_from_shared_reads_and_shrunk():
    reads = []
    for i in range(40):
        reads.append(Read(f"s{i}", "harsh", 10))
        reads.append(Read(f"s{i}", "fair", 13))
    stats = calibration.reader_stats(reads)
    assert stats["harsh"].raw_leniency == pytest.approx(-3.0)
    assert stats["harsh"].leniency == pytest.approx(-3.0 * 40 / 48, abs=0.01)
    assert stats["fair"].leniency > 0
    assert calibration.adjusted_total(10, "harsh", stats) == pytest.approx(12.5, abs=0.01)
    assert calibration.adjusted_total(10, "nobody", stats) == 10


def test_a_reader_with_no_shared_reads_is_left_alone():
    stats = calibration.reader_stats([Read("a", "solo", 18)])
    assert stats["solo"].leniency == 0
    assert stats["solo"].correlation is None


@given(st.lists(st.integers(4, 20), min_size=1, max_size=3))
def test_consensus_stays_within_the_reads(totals):
    outcome = rubric.after_read(totals, disagreement=5, threshold=14)
    if outcome.consensus is not None:
        assert min(totals) <= outcome.consensus <= max(totals)


@given(st.floats(-30, 50, allow_nan=False))
def test_band_is_always_a_valid_category(total):
    assert 0 <= calibration.band(total) < len(calibration.BANDS)
