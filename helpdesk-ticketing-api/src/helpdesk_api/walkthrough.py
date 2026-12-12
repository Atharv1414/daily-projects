"""A scripted tour of one ticket's life through the real HTTP API (in-process, in-memory database)."""

from __future__ import annotations

from datetime import datetime
from zoneinfo import ZoneInfo

from fastapi.testclient import TestClient

from . import services
from .clock import FakeClock
from .main import create_app
from .simulation import demo_settings

LONDON = ZoneInfo("Europe/London")


def _local(value: str | None) -> str:
    if value is None:
        return "-"
    return datetime.fromisoformat(value).astimezone(LONDON).strftime("%a %d %b %H:%M")


def run_walkthrough() -> list[str]:
    """Return the lines of the tour; ``helpdesk-api walkthrough`` prints them."""
    clock = FakeClock(datetime(2026, 12, 18, 16, 45, tzinfo=LONDON))  # Friday, 45 minutes before close
    app = create_app(demo_settings(), clock=clock)
    with app.state.session_factory.begin() as session:
        services.register_user(
            session,
            email="owen@harbourside.co.uk",
            name="Owen Price",
            password="agent-password-1",
            role="agent",
            team="identity",
            now=clock.now(),
            iterations=1_000,
        )
    out: list[str] = []
    client = TestClient(app)

    def log(method: str, path: str, response, note: str = "") -> None:
        out.append(f"{method:<5} {path:<28} -> {response.status_code}  {note}".rstrip())

    def token(email: str, password: str) -> dict:
        r = client.post("/auth/token", json={"email": email, "password": password})
        return {"Authorization": f"Bearer {r.json()['access_token']}"}

    r = client.post(
        "/auth/register",
        json={
            "email": "amelia.hughes@harbourside.co.uk",
            "name": "Amelia Hughes",
            "password": "requester-pass-1",
        },
    )
    log("POST", "/auth/register", r, f"requester #{r.json()['id']}")
    amelia = token("amelia.hughes@harbourside.co.uk", "requester-pass-1")
    owen = token("owen@harbourside.co.uk", "agent-password-1")

    r = client.post(
        "/tickets",
        headers=amelia,
        json={
            "subject": "Need access to finance share",
            "description": "Starting month-end close on Monday.",
            "category": "access",
            "impact": "medium",
            "urgency": "medium",
        },
    )
    t = r.json()
    log("POST", "/tickets", r, f"{t['reference']} {t['priority']} -> {t['assignee']['name']} ({t['team']})")
    out.append(
        f"      raised {_local(t['created_at'])}; respond by {_local(t['sla']['response_due_at'])}, "
        f"resolve by {_local(t['sla']['resolution_due_at'])}"
    )
    tid, etag = t["id"], r.headers["ETag"]

    clock.set(datetime(2026, 12, 21, 9, 40, tzinfo=LONDON))
    r = client.post(f"/tickets/{tid}/comments", headers=owen, json={"body": "Which cost centre is this for?"})
    log("POST", f"/tickets/{tid}/comments", r, "first public reply, Monday 09:40")
    r = client.get(f"/tickets/{tid}", headers=owen)
    etag = r.headers["ETag"]
    out.append(f"      response SLA: {r.json()['sla']['response_status']}")

    r = client.post(
        f"/tickets/{tid}/transitions", headers={**owen, "If-Match": etag}, json={"to": "pending_customer"}
    )
    log(
        "POST",
        f"/tickets/{tid}/transitions",
        r,
        f"-> pending_customer, clock {r.json()['sla']['resolution_status']}",
    )
    stale = etag
    etag = r.headers["ETag"]

    r = client.patch(f"/tickets/{tid}", headers={**owen, "If-Match": stale}, json={"priority": "P2"})
    log("PATCH", f"/tickets/{tid}", r, f"stale If-Match {stale}: {r.json()['error']['code']}")

    clock.set(datetime(2026, 12, 22, 11, 10, tzinfo=LONDON))
    r = client.post(f"/tickets/{tid}/comments", headers=amelia, json={"body": "Cost centre FIN-204."})
    log("POST", f"/tickets/{tid}/comments", r, "customer replies Tuesday 11:10")
    r = client.get(f"/tickets/{tid}", headers=owen)
    t, etag = r.json(), r.headers["ETag"]
    out.append(
        f"      back to {t['status']}; resolve-by moved to {_local(t['sla']['resolution_due_at'])} "
        f"(clock stopped for {t['sla']['paused_minutes']:g} business minutes)"
    )

    r = client.get("/tickets?breached=true", headers=amelia)
    log("GET", "/tickets?breached=true", r, f"{r.json()['total']} breached")

    clock.set(datetime(2026, 12, 22, 14, 5, tzinfo=LONDON))
    r = client.post(
        f"/tickets/{tid}/transitions",
        headers={**owen, "If-Match": etag},
        json={"to": "resolved", "note": "Added to FIN-Share-RW group."},
    )
    t = r.json()
    log(
        "POST",
        f"/tickets/{tid}/transitions",
        r,
        f"-> resolved, resolution SLA {t['sla']['resolution_status']}",
    )

    r = client.post(
        f"/tickets/{tid}/comments", headers=amelia, json={"body": "note to self", "internal": True}
    )
    log(
        "POST",
        f"/tickets/{tid}/comments",
        r,
        f"requester writes an internal note: {r.json()['error']['code']}",
    )

    r = client.get(f"/tickets/{tid}/events", headers=owen)
    log("GET", f"/tickets/{tid}/events", r, " > ".join(e["detail"].get("new", e["kind"]) for e in r.json()))
    client.close()
    app.state.engine.dispose()
    return out
