from __future__ import annotations

import pytest

from pharmacy_cdc_pipeline.cli import main
from pharmacy_cdc_pipeline.config import Settings
from pharmacy_cdc_pipeline.scenario import run_scenario


def test_settings_read_the_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("PHARMACY_CDC_CHUNK_SIZE", "250")
    assert Settings().chunk_size == 250


def test_settings_reject_nonsense(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("PHARMACY_CDC_POLL_SIZE", "0")
    with pytest.raises(ValueError, match="must be positive"):
        Settings()


def test_full_scenario_survives_every_fault_and_reconciles() -> None:
    result = run_scenario(patients=200, history_steps=800, stream_rounds=8, steps_per_round=150)
    assert result.crash_recovered
    assert result.halted_reason is not None and "type change" in result.halted_reason
    assert result.quarantined > 0 and result.resnapshot_rows > 0
    assert result.duplicates_dropped > 0
    assert all(r.ok for r in result.reconciliation), [r for r in result.reconciliation if not r.ok]
    assert len(result.rounds) == 8


def test_cli_demo_and_bench_run(tmp_path, capsys: pytest.CaptureFixture[str]) -> None:
    code = main(
        [
            "demo",
            "--patients",
            "150",
            "--history",
            "500",
            "--rounds",
            "4",
            "--steps",
            "100",
            "--charts",
            str(tmp_path),
        ]
    )
    out = capsys.readouterr().out
    assert code == 0
    assert "Reconciliation" in out and "match" in out
    assert (tmp_path / "rounds.png").stat().st_size > 10_000
    assert main(["bench", "--patients", "200", "--history", "500", "--stream", "300"]) == 0
    assert "events/s" in capsys.readouterr().out
