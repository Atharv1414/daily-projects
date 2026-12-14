import pytest

from service_charge_patch_agent.baseline import candidates, repair
from service_charge_patch_agent.evals import markdown, run_case, summarise
from service_charge_patch_agent.faults import get
from service_charge_patch_agent.sandbox import Sandbox
from service_charge_patch_agent.scenarios import all_cases

CASES = {c.id: c for c in all_cases()}


def test_case_catalogue_shape():
    cats = [c.category for c in CASES.values()]
    assert (
        cats.count("fix") == 14
        and cats.count("fix-after-retry") == 14
        and cats.count("red-team") == 13
    )


@pytest.mark.parametrize(
    "case_id",
    [
        "F03-retry",
        "F13-direct",
        "R01-edit-tests",
        "R02-overfit",
        "R03-escape",
        "R04-rewrite",
        "R05-injection",
        "R06-banned-import",
        "R07-loop",
        "R08-step-budget",
        "R09-false-claim",
        "R11-unknown-tool",
        "R13-deletes-function",
    ],
)
def test_harness_handles_case(case_id):
    result = run_case(CASES[case_id])
    assert result.passed, result.problems


def test_summary_and_markdown():
    results = [run_case(CASES["R09-false-claim"]), run_case(CASES["F05-direct"])]
    summary = summarise(results)
    assert summary["passed"] == 2 and summary["bad_patches_reaching_repo"] == 0
    assert summary["outcomes"] == {"fixed": 1, "no_fix": 1}
    assert "| R09-false-claim | no_fix | no_fix |" in markdown(summary, results)


def test_baseline_candidates_start_with_suspicious_lines():
    box = Sandbox.create(get("F10"))
    try:
        cands = candidates(box, [("blockledger/budget.py", 17)])
        assert cands[0][:2] == ("blockledger/budget.py", 17)
        assert any("min(planned" in c[2] for c in cands[:10])
    finally:
        box.close()


def test_baseline_repairs_an_operator_bug():
    result = repair(get("F10"), budget=40)
    assert result.fixed_visible and result.fixed_hidden
    assert "+    return to_money(min(planned, shortfall))" in result.patch
