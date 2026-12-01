import json

import pytest

from ae_admission_mlops.cli import main

PATIENT = {
    "attendance_id": "ED-TEST-1",
    "arrival_at": "2026-12-01T03:15:00",
    "age": 84,
    "sex": "F",
    "arrival_mode": "ambulance",
    "triage_category": 2,
    "news2": 6,
    "complaint_group": "frailty_falls",
    "imd_decile": 3,
    "prior_attendances_12m": 2,
    "care_home": True,
}


@pytest.fixture
def simulated(small_settings, tmp_path, capsys):
    assert (
        main(
            [
                "simulate",
                "--start",
                "2026-01",
                "--end",
                "2026-04",
                "--reports",
                str(tmp_path / "reports"),
            ]
        )
        == 0
    )
    capsys.readouterr()
    return small_settings


def test_registry_audit_and_rollback(simulated, capsys):
    assert main(["registry"]) == 0
    listing = capsys.readouterr().out
    assert "champion: v" in listing
    assert main(["audit"]) == 0
    assert "gate passed" in capsys.readouterr().out
    # January's first model and April's stale-champion replacement give a history to roll back.
    assert main(["rollback", "--reason", "drill"]) == 0
    assert "champion rolled back" in capsys.readouterr().out
    assert main(["rollback", "--reason", "again"]) == 1
    assert "no earlier version" in capsys.readouterr().err


def test_score_returns_a_probability(simulated, capsys):
    assert main(["score", "--json", json.dumps(PATIENT)]) == 0
    response = json.loads(capsys.readouterr().out)
    assert 0.5 < response["admission_probability"] < 1.0
    assert response["flag_for_bed_team"] is True


def test_score_rejects_invalid_input(simulated, capsys):
    bad = {**PATIENT, "age": 140, "triage_colour": "red"}
    assert main(["score", "--json", json.dumps(bad)]) == 2
    err = capsys.readouterr().err
    assert "age" in err and "triage_colour" in err


def test_drift_command(simulated, capsys):
    assert main(["drift", "--month", "2026-07"]) == 0
    out = capsys.readouterr().out
    assert "news2" in out and "overall: alert" in out


def test_validate_command_reports_issues(small_settings, capsys):
    assert main(["validate", "--month", "2026-07"]) == 0
    out = capsys.readouterr().out
    assert "null_rate news2" in out
