import pytest

from cycle_hire_table import __version__
from cycle_hire_table.cli import main
from cycle_hire_table.pipeline import run_demo


def test_end_to_end_demo_passes_every_check(tmp_path):
    report = run_demo(tmp_path / "demo", seed=11, weekday_trips=300)
    failed = [name for s in report.steps for name, ok in s.checks.items() if not ok]
    assert failed == []
    assert len(report.steps) == 11
    assert report.metrics["files_after_compaction"] < report.metrics["files_before_compaction"]
    assert report.metrics["erased_trips"] > 0
    assert "ALL CHECKS PASSED" in report.render()


def test_cli_lifecycle(tmp_path, capsys):
    path = str(tmp_path / "trips")
    assert main(["init", path, "--days", "2"]) == 0
    assert (
        main(["query", path, "SELECT count(*) AS n FROM trips", "--where", "started_at >= 2026-11-03"]) == 0
    )
    out = capsys.readouterr().out
    assert "read 1 of 2 files; 1 pruned by partition" in out
    assert main(["files", path]) == 0
    assert "2026-11-02" in capsys.readouterr().out
    assert main(["query", path, "SELECT 1", "--snapshot", "1"]) == 0
    assert main(["compact", path]) == 0
    assert "nothing to compact" in capsys.readouterr().out
    assert main(["rollback", path, "1"]) == 0
    assert main(["expire", path, "--retain-last", "1"]) == 0
    assert main(["history", path]) == 0
    assert "append" in capsys.readouterr().out


def test_cli_reports_errors_without_a_traceback(tmp_path, capsys):
    assert main(["history", str(tmp_path / "nope")]) == 2
    assert "error: no table" in capsys.readouterr().err
    with pytest.raises(SystemExit):
        main(["--version"])
    assert __version__ in capsys.readouterr().out


def test_cli_demo_command(tmp_path, capsys, monkeypatch):
    import cycle_hire_table.cli as cli

    monkeypatch.setattr(
        cli, "run_demo", lambda workdir, seed: run_demo(workdir, seed=seed, weekday_trips=250)
    )
    assert main(["demo", "--workdir", str(tmp_path / "d")]) == 0
    assert "ALL CHECKS PASSED" in capsys.readouterr().out
