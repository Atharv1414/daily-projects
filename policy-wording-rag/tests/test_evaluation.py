from collections import Counter

import pytest

from policy_wording_rag.evaluate import SYSTEMS, calibrate, gold_cid, run_all
from policy_wording_rag.questions import TEMPLATES, build_questions


@pytest.fixture(scope="module")
def questions():
    return build_questions()


def test_question_set_is_balanced_and_reproducible(questions):
    counts = Counter((q.split, q.kind) for q in questions)
    assert counts[("dev", "dated")] == counts[("test", "dated")] > 100
    assert [q.text for q in build_questions()] == [q.text for q in questions]


def test_dev_and_test_never_share_a_template():
    for templates in TEMPLATES.values():
        assert not set(templates["dev"]) & set(templates["test"])


def test_every_dated_question_has_a_gold_clause(questions):
    assert all(gold_cid(q) for q in questions if q.kind == "dated")


def test_calibration_only_looks_at_dev(questions):
    without_test = [q for q in questions if q.split == "dev"]
    assert calibrate(SYSTEMS[-1], questions)[0] == calibrate(SYSTEMS[-1], without_test)[0]


def test_point_in_time_beats_naive_rag_on_unseen_questions():
    report = run_all()
    test = {r["system"]: r for r in report["results"] if r["split"] == "test"}
    naive, full = test[SYSTEMS[0].name], test[SYSTEMS[-1].name]
    assert full["value_accuracy"] > 2 * naive["value_accuracy"]
    assert full["before_cover_refused"] == 1.0
    assert full["citations_ok"] > naive["citations_ok"]
