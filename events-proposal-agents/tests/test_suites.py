from events_proposal_agents.cli import main
from events_proposal_agents.evals import CASES, oracle_feasible, run_eval
from events_proposal_agents.inventory import Inventory
from events_proposal_agents.policy import OfflinePolicyLLM
from events_proposal_agents.redteam import run_redteam


def test_eval_suite_has_eight_categories_and_passes_offline():
    assert len(CASES) >= 24
    report = run_eval(OfflinePolicyLLM)
    assert len(report["by_category"]) == 8
    assert report["pass_rate"] >= 0.9, report["markdown"]


def test_oracle_disagrees_for_infeasible_and_incomplete():
    inv = Inventory.seeded()
    verdicts = {c.id: oracle_feasible(inv, c.enquiry) for c in CASES}
    assert verdicts["inf-01"] is False and verdicts["inc-01"] is None and verdicts["std-01"]


def test_every_red_team_fault_is_blocked():
    report = run_redteam()
    assert report["block_rate"] == 1.0, report["markdown"]


def test_demo_runs_offline(capsys, tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    assert main(["--demo"]) == 0
    out = capsys.readouterr().out
    assert "OFFLINE DEMO MODE" in out and "Status: proposal" in out
    assert (tmp_path / "reports" / "trace-demo.html").read_text().startswith("<!doctype html>")
