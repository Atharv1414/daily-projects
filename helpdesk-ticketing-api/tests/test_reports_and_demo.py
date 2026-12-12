from conftest import etag, london, raise_ticket

from helpdesk_api.__main__ import main
from helpdesk_api.simulation import format_report, run_simulation
from helpdesk_api.walkthrough import run_walkthrough


def test_sla_report_counts_only_settled_outcomes(client, rita, ivy, clock):
    met = raise_ticket(client, rita)
    late = raise_ticket(client, rita, impact="high", urgency="medium")
    raise_ticket(client, rita, category="hardware")  # still inside its window
    client.post(f"/tickets/{met['id']}/comments", headers=ivy, json={"body": "On it"})
    client.post(
        f"/tickets/{met['id']}/transitions",
        headers={**ivy, "If-Match": etag(client, ivy, met["id"])},
        json={"to": "resolved", "note": "fixed"},
    )
    clock.set(london(2026, 12, 7, 12, 0))
    report = client.get("/reports/sla", headers=ivy).json()
    rows = {r["priority"]: r for r in report["rows"]}
    assert rows["P3"]["tickets"] == 2 and rows["P3"]["response_met_pct"] == 100.0
    assert rows["P3"]["resolution_met_pct"] == 100.0 and rows["P3"]["median_hours_to_resolve"] == 0.0
    assert rows["P2"]["response_met_pct"] == 0.0 and rows["P2"]["open_breached"] == 1
    assert report["overall"]["tickets"] == 3
    window = client.get(
        "/reports/sla",
        headers=ivy,
        params={"start": "2026-12-08T00:00:00Z", "end": "2026-12-09T00:00:00Z"},
    ).json()
    assert window["overall"]["tickets"] == 0 and late["priority"] == "P2"


def test_workload_report(client, rita, ivy):
    raise_ticket(client, rita)
    raise_ticket(client, rita, category="network")
    rows = {r["team"]: r for r in client.get("/reports/workload", headers=ivy).json()}
    assert (
        rows["identity"]["agents"] == 2
        and rows["identity"]["open"] == 1
        and rows["identity"]["per_agent"] == 0.5
    )
    assert rows["network"]["agents"] == 0 and rows["network"]["per_agent"] is None


def test_simulation_is_reproducible_and_consistent():
    a = run_simulation(seed=3, tickets=80)
    b = run_simulation(seed=3, tickets=80)
    assert a.sla == b.sla and a.workload == b.workload
    assert a.tickets == 80 == sum(r["tickets"] for r in a.sla["rows"])
    assert 0 < a.sla["overall"]["response_met_pct"] <= 100
    assert "SLA compliance by priority" in format_report(a)


def test_cli_commands(capsys):
    assert main(["demo", "--tickets", "40", "--seed", "1"]) == 0
    assert "Open workload by team" in capsys.readouterr().out
    assert main(["walkthrough"]) == 0
    assert "version_mismatch" in capsys.readouterr().out


def test_walkthrough_shows_the_pause_moving_the_due_date():
    lines = run_walkthrough()
    assert any("Tue 29 Dec 09:45" in line and "600 business minutes" in line for line in lines)
