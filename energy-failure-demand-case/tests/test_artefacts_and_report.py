import re

import pytest

from energy_failure_demand_case import artefacts as a
from energy_failure_demand_case import config as c
from energy_failure_demand_case.cli import money, summary
from energy_failure_demand_case.report import backlog, business_case, write_all


def test_artefacts_follow_their_own_rules():
    a.check()


def test_a_broken_raci_is_caught(monkeypatch):
    monkeypatch.setitem(a.RACI, "Nobody owns this", ("R", "C", "I", "I", "I", "I"))
    with pytest.raises(ValueError, match="exactly one A"):
        a.check()


def test_everything_the_chosen_option_fixes_has_a_story(results):
    promised = set(next(o for o in c.OPTIONS if o.id == "fix").prevented)
    delivered = {cause for s in a.BACKLOG if s.priority in ("Must", "Should") for cause in s.causes}
    assert promised <= delivered


def test_ids_are_unique_and_owners_exist():
    ids = [s.id for s in a.BACKLOG]
    assert len(ids) == len(set(ids))
    assert {k.owner for k in a.KPIS} | {r.owner for r in a.RISKS} <= set(a.ROLES)


def test_risks_are_scored():
    assert all(1 <= r.likelihood <= 5 and 1 <= r.impact <= 5 for r in a.RISKS)


@pytest.mark.parametrize(
    ("value", "text"), [(1_234_567, "£1.23m"), (-45_600, "-£46k"), (999_600, "£1.00m"), (0, "£0k")]
)
def test_money(value, text):
    assert money(value) == text


def test_the_report_is_complete(results):
    text = business_case(results)
    assert not re.search(
        r"\bnan\b|\bNone\b|\{", text.replace("{Settled?}", "").replace("{Reading sent?}", "")
    )
    for option in c.OPTIONS:
        assert option.name in text
    assert f"{results.summary.failure_share:.0%} of contacts shouldn't" in text


def test_stories_quote_the_hours_they_remove(results):
    text = backlog(results)
    assert text.count("```gherkin") == len(a.BACKLOG)
    assert "hours a year" in text


def test_everything_is_written(results, tmp_path):
    paths = write_all(results, tmp_path)
    assert len(paths) == 9
    assert all(p.stat().st_size > 1000 for p in paths)
    text = (tmp_path / "BUSINESS_CASE.md").read_text(encoding="utf-8")
    for image in re.findall(r"\((charts/\w+\.png)\)", text):
        assert (tmp_path / image).exists()


def test_summary_names_the_recommendation(results):
    assert results.recommended.name in summary(results).splitlines()[-1]
