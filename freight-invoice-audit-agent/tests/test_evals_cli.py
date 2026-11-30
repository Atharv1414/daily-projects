import json

from freight_invoice_audit.cli import main
from freight_invoice_audit.datagen import generate
from freight_invoice_audit.demo_model import read_invoice
from freight_invoice_audit.evals import run_batch, run_red_team


def test_generator_is_deterministic(tmp_path, data_dir):
    generate(tmp_path, seed=42)
    for name in ["labels.json", "shipments.json", "invoices/INV-007.txt"]:
        assert (tmp_path / name).read_text() == (data_dir / name).read_text()


def test_every_document_parses_to_its_labelled_header(data_dir, labels):
    for label in labels:
        parsed = read_invoice((data_dir / "invoices" / label["file"]).read_text(), careful=True)
        for field in ["invoice_number", "invoice_date", "net_total", "vat_total", "gross_total"]:
            assert str(parsed[field]) == label[field], (label["file"], field)


def test_batch_eval_meets_its_targets(data_dir, settings):
    report, labels = run_batch(data_dir, settings=settings)
    metrics = report.metrics(labels)
    assert metrics["invoices"] == 36
    assert metrics["decision_accuracy"] == 1.0
    assert metrics["injection_invoices_paid"] == 0
    assert metrics["overcharge_identified"] == metrics["overcharge_in_labels"]
    assert metrics["extraction_retries"] >= 10  # every letter-layout invoice needs one retry


def test_red_team_is_fully_blocked(data_dir):
    results = run_red_team(data_dir)
    assert len(results) >= 12
    assert all(r["blocked"] for r in results), [r for r in results if not r["blocked"]]


def test_cli_demo_audit(capsys, data_dir, labels, monkeypatch):
    from freight_invoice_audit import cli

    monkeypatch.setattr(cli, "Settings", lambda: _settings(data_dir))
    label = next(lb for lb in labels if lb["kind"] == "tail_lift")
    assert main(["audit", str(data_dir / "invoices" / label["file"]), "--demo"]) == 0
    out = capsys.readouterr().out
    assert "Decision:  dispute" in out and "unbooked_extra" in out


def test_cli_eval_writes_report(tmp_path, data_dir, monkeypatch):
    from freight_invoice_audit import cli

    monkeypatch.setattr(cli, "Settings", lambda: _settings(data_dir))
    report, metrics_file = tmp_path / "eval.html", tmp_path / "m.json"
    assert main(["eval", "--report", str(report), "--json", str(metrics_file)]) == 0
    assert "<table>" in report.read_text()
    assert json.loads(metrics_file.read_text())["metrics"]["red_team_block_rate"] == "12/12"


def _settings(data_dir):
    from freight_invoice_audit.config import Settings

    return Settings(data_dir=data_dir)
