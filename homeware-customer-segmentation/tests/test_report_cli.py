import json

import pytest

from homeware_segmentation.cli import main
from homeware_segmentation.report import format_console, run_analysis, summary_dict


@pytest.fixture(scope="module")
def result(raw_orders):
    return run_analysis(raw_orders)


def test_summary_is_consistent(result):
    s = summary_dict(result)
    assert s["customers"] == len(result.scored)
    assert sum(v["customers"] for v in s["segments"].values()) == s["customers"]
    assert s["rules"]["actionable"] <= s["rules"]["significant"] <= s["rules"]["tested"]
    json.dumps(s)  # serialisable


def test_console_mentions_every_section(result):
    text = format_console(result)
    for heading in ("Champions", "Hold-out", "K-means", "Basket rules", "reconciles: True"):
        assert heading in text


def test_cli_analyse_writes_tables_and_charts(tmp_path, capsys):
    out, figs = tmp_path / "out", tmp_path / "figs"
    code = main(["analyse", "--customers", "400", "--seed", "5", "--out", str(out), "--figures", str(figs)])
    assert code == 0
    assert (out / "summary.json").exists() and (out / "association_rules.csv").exists()
    assert len(list(figs.glob("*.png"))) == 5
    assert "Champions" in capsys.readouterr().out


def test_cli_generate_then_analyse_from_csv(tmp_path):
    csv = tmp_path / "orders.csv"
    assert main(["generate", "--customers", "300", "--out", str(csv)]) == 0
    assert main(["analyse", "--input", str(csv), "--out", str(tmp_path / "o")]) == 0


def test_cli_recommend(capsys):
    assert main(["recommend", "--customers", "800", "--seed", "7", "Glass Cafetiere 8 Cup"]) == 0
    assert "Stoneware Mug" in capsys.readouterr().out
    assert main(["recommend", "--customers", "800", "--seed", "7", "Unknown Product"]) == 1
