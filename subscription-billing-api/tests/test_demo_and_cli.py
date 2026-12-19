from subscription_billing.__main__ import main
from subscription_billing.demo import render, simulate


def test_simulation_is_reproducible_and_reconciles():
    rows_a, final_a = simulate(days=90, seed=3)
    rows_b, final_b = simulate(days=90, seed=3)
    assert rows_a == rows_b and final_a == final_b
    assert [r.month for r in rows_a] == ["Jan 2026", "Feb 2026", "Mar 2026"]
    assert sum(r.collected_pence for r in rows_a) == final_a["collected_pence"]
    assert final_a["mrr_pence"] == rows_a[-1].mrr_pence > 0
    assert "Final MRR" in render(rows_a, final_a)


def test_cli_demo_prints_the_report(capsys):
    assert main(["demo", "--days", "31", "--seed", "1"]) == 0
    out = capsys.readouterr().out
    assert out.splitlines()[0].startswith("Month")
    assert "Jan 2026" in out
