import json

from saas_retention.cli import main
from saas_retention.report import format_summary, run_analysis


def test_run_analysis_writes_charts_and_summary(tmp_path):
    s = run_analysis(n_accounts=400, seed=3, out_dir=tmp_path)
    for name in ("1_mrr_movements", "2_cohort_retention", "3_survival_by_plan", "4_churn_drivers"):
        assert (tmp_path / "figures" / f"{name}.png").stat().st_size > 10_000
    saved = json.loads((tmp_path / "summary.json").read_text())
    assert saved["accounts"] == 400
    assert 0 < s["grr_latest"] <= s["nrr_latest"]
    assert "NRR / GRR" in format_summary(s)


def test_cli_generate_and_report(tmp_path, capsys):
    assert main(["generate", "--accounts", "100", "--out", str(tmp_path / "raw")]) == 0
    assert (tmp_path / "raw" / "accounts.csv").exists()
    assert main(["report", "--accounts", "300", "--out", str(tmp_path / "docs")]) == 0
    assert "Starter price rise" in capsys.readouterr().out
