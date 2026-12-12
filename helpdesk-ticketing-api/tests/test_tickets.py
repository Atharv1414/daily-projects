from datetime import datetime

from conftest import LONDON, etag, london, raise_ticket


def local(value: str) -> datetime:
    return datetime.fromisoformat(value).astimezone(LONDON)


def test_create_sets_priority_due_dates_and_routes_to_least_loaded_agent(client, rita):
    first = raise_ticket(client, rita)
    second = raise_ticket(client, rita)
    assert first["priority"] == "P3" and first["status"] == "open" and first["team"] == "identity"
    assert {first["assignee"]["name"], second["assignee"]["name"]} == {"Ivy", "Ian"}
    assert local(first["sla"]["response_due_at"]) == london(2026, 12, 7, 14, 0)
    assert first["reference"] == "HD-000001"


def test_ticket_stays_new_when_no_agent_covers_the_team(client, rita, ivy):
    t = raise_ticket(client, rita, category="network")
    assert t["status"] == "new" and t["assignee"] is None
    r = client.get("/tickets?assignee=none", headers=ivy)
    assert [x["id"] for x in r.json()["items"]] == [t["id"]]
    r = client.post(
        f"/tickets/{t['id']}/transitions",
        headers={**ivy, "If-Match": etag(client, ivy, t["id"])},
        json={"to": "open"},
    )
    assert r.json()["error"]["code"] == "unassigned"
    r = client.patch(
        f"/tickets/{t['id']}",
        headers={**ivy, "If-Match": etag(client, ivy, t["id"])},
        json={"assignee_id": 2},
    )
    assert r.status_code == 200 and r.json()["status"] == "open" and r.json()["team"] == "identity"


def test_requesters_only_see_their_own_tickets(client, rita, sam, ivy):
    t = raise_ticket(client, rita)
    raise_ticket(client, sam)
    assert client.get(f"/tickets/{t['id']}", headers=sam).status_code == 404
    assert client.get("/tickets", headers=sam).json()["total"] == 1
    assert client.get("/tickets", headers=ivy).json()["total"] == 2


def test_internal_notes_are_hidden_from_requesters(client, rita, ivy):
    t = raise_ticket(client, rita)
    client.post(f"/tickets/{t['id']}/comments", headers=ivy, json={"body": "Check AD sync", "internal": True})
    client.post(f"/tickets/{t['id']}/comments", headers=ivy, json={"body": "Reset done, try again"})
    assert len(client.get(f"/tickets/{t['id']}/comments", headers=ivy).json()) == 2
    assert [c["body"] for c in client.get(f"/tickets/{t['id']}/comments", headers=rita).json()] == [
        "Reset done, try again"
    ]
    assert client.get(f"/tickets/{t['id']}/events", headers=rita).status_code == 403


def test_first_response_is_the_first_public_agent_reply(client, rita, ivy, clock):
    t = raise_ticket(client, rita)
    client.post(f"/tickets/{t['id']}/comments", headers=ivy, json={"body": "note", "internal": True})
    assert client.get(f"/tickets/{t['id']}", headers=ivy).json()["first_response_at"] is None
    clock.advance(minutes=30)
    client.post(f"/tickets/{t['id']}/comments", headers=ivy, json={"body": "On it"})
    body = client.get(f"/tickets/{t['id']}", headers=ivy).json()
    assert body["sla"]["response_status"] == "met" and local(body["first_response_at"]) == london(
        2026, 12, 7, 10, 30
    )


def test_waiting_on_customer_pauses_the_clock_and_their_reply_resumes_it(client, rita, ivy, clock):
    t = raise_ticket(client, rita)
    original_due = local(t["sla"]["resolution_due_at"])
    clock.set(london(2026, 12, 7, 15, 0))
    r = client.post(
        f"/tickets/{t['id']}/transitions",
        headers={**ivy, "If-Match": etag(client, ivy, t["id"])},
        json={"to": "pending_customer"},
    )
    assert r.json()["sla"]["resolution_status"] == "paused" and r.json()["sla"]["resolution_due_at"] is None
    clock.set(london(2026, 12, 8, 11, 0))  # 150 minutes Monday + 120 minutes Tuesday = 270 paused
    client.post(f"/tickets/{t['id']}/comments", headers=rita, json={"body": "Still locked out"})
    body = client.get(f"/tickets/{t['id']}", headers=ivy).json()
    assert body["status"] == "open" and body["sla"]["paused_minutes"] == 270
    from helpdesk_api.sla import BUSINESS

    assert BUSINESS.minutes_between(original_due, local(body["sla"]["resolution_due_at"])) == 270


def test_if_match_is_required_and_stale_versions_are_rejected(client, rita, ivy):
    t = raise_ticket(client, rita)
    url = f"/tickets/{t['id']}"
    r = client.patch(url, headers=ivy, json={"priority": "P2"})
    assert r.status_code == 428
    assert client.patch(url, headers={**ivy, "If-Match": "abc"}, json={"priority": "P2"}).status_code == 428
    current = etag(client, ivy, t["id"])
    r = client.patch(url, headers={**ivy, "If-Match": current}, json={"priority": "P2"})
    assert r.status_code == 200 and r.headers["ETag"] != current
    r = client.patch(url, headers={**ivy, "If-Match": f"W/{current}"}, json={"priority": "P1"})
    assert r.status_code == 412 and r.json()["error"]["code"] == "version_mismatch"


def test_priority_change_recalculates_due_dates(client, rita, ivy):
    t = raise_ticket(client, rita)
    r = client.patch(
        f"/tickets/{t['id']}",
        headers={**ivy, "If-Match": etag(client, ivy, t["id"])},
        json={"priority": "P1"},
    )
    assert local(r.json()["sla"]["response_due_at"]) == london(2026, 12, 7, 10, 15)
    assert local(r.json()["sla"]["resolution_due_at"]) == london(2026, 12, 7, 14, 0)
    assert (
        client.patch(
            f"/tickets/{t['id']}", headers={**rita, "If-Match": r.headers["ETag"]}, json={"priority": "P4"}
        ).status_code
        == 403
    )


def test_workflow_rules(client, rita, ivy):
    t = raise_ticket(client, rita)
    url = f"/tickets/{t['id']}/transitions"

    def move(headers, to, note=None):
        return client.post(
            url, headers={**headers, "If-Match": etag(client, ivy, t["id"])}, json={"to": to, "note": note}
        )

    assert move(ivy, "closed").json()["error"]["code"] == "invalid_transition"
    assert move(rita, "pending_customer").status_code == 403
    assert move(ivy, "resolved").json()["error"]["code"] == "resolution_note_required"
    assert move(ivy, "resolved", "Password reset").json()["sla"]["resolution_status"] == "met"
    reopened = move(rita, "open")
    assert reopened.status_code == 200 and reopened.json()["reopened_count"] == 1
    move(ivy, "resolved", "Reset again and cleared cached credentials")
    assert move(rita, "closed").json()["status"] == "closed"
    r = client.post(f"/tickets/{t['id']}/comments", headers=rita, json={"body": "thanks"})
    assert r.json()["error"]["code"] == "ticket_closed"
    r = client.patch(f"/tickets/{t['id']}", headers={**ivy, "If-Match": etag(client, ivy, t["id"])}, json={})
    assert r.json()["error"]["code"] == "ticket_closed"


def test_reopen_window_and_auto_close(client, rita, ivy, admin, clock):
    t = raise_ticket(client, rita)
    url = f"/tickets/{t['id']}/transitions"
    client.post(
        url, headers={**ivy, "If-Match": etag(client, ivy, t["id"])}, json={"to": "resolved", "note": "done"}
    )
    clock.set(london(2026, 12, 14, 10, 30))  # 5 business days and a bit later
    r = client.post(url, headers={**rita, "If-Match": etag(client, ivy, t["id"])}, json={"to": "open"})
    assert r.json()["error"]["code"] == "reopen_window_passed"
    assert client.post("/admin/auto-close", headers=admin).json() == {"closed": ["HD-000001"]}
    assert client.get(f"/tickets/{t['id']}", headers=ivy).json()["status"] == "closed"


def test_worklist_filters_sorting_and_pagination(client, rita, ivy, clock):
    p4 = raise_ticket(client, rita, impact="low", urgency="low", subject="Need a new mouse please")
    p2 = raise_ticket(client, rita, impact="high", urgency="medium", subject="Finance share access")
    raise_ticket(client, rita, category="hardware", subject="Laptop will not boot")
    items = client.get("/tickets?team=identity", headers=ivy).json()["items"]
    assert [i["id"] for i in items] == [p2["id"], p4["id"]]  # soonest due first
    newest = client.get("/tickets?sort=-created_at&limit=1", headers=ivy).json()
    assert newest["total"] == 3 and len(newest["items"]) == 1
    assert client.get("/tickets?q=LAPTOP", headers=ivy).json()["total"] == 1
    assert client.get("/tickets?priority=P2", headers=ivy).json()["items"][0]["id"] == p2["id"]
    assert client.get("/tickets?status=new", headers=ivy).json()["total"] == 0
    mine = client.get(f"/tickets?assignee={p2['assignee']['id']}", headers=ivy).json()["total"]
    assert mine >= 1 and client.get("/tickets?assignee=me", headers=ivy).json()["total"] >= 0
    clock.set(london(2026, 12, 7, 12, 0))  # P2 response (1h) is now overdue
    breached = client.get("/tickets?breached=true", headers=ivy).json()
    assert [i["id"] for i in breached["items"]] == [p2["id"]]
    assert client.get("/tickets?breached=false&sort=-created_at", headers=ivy).json()["total"] == 2
    assert client.get("/tickets?limit=0", headers=ivy).status_code == 422


def test_audit_trail_records_every_change(client, rita, ivy):
    t = raise_ticket(client, rita)
    client.post(f"/tickets/{t['id']}/comments", headers=ivy, json={"body": "On it"})
    client.patch(
        f"/tickets/{t['id']}",
        headers={**ivy, "If-Match": etag(client, ivy, t["id"])},
        json={"priority": "P2", "assignee_id": 3},
    )
    events = client.get(f"/tickets/{t['id']}/events", headers=ivy).json()
    assert [e["kind"] for e in events] == [
        "created",
        "assigned",
        "first_response",
        "priority_changed",
        "assigned",
    ]
    assert events[3]["detail"] == {"new": "P2", "old": "P3"}


def test_invalid_assignee_and_internal_note_by_requester(client, rita, ivy):
    t = raise_ticket(client, rita)
    r = client.patch(
        f"/tickets/{t['id']}",
        headers={**ivy, "If-Match": etag(client, ivy, t["id"])},
        json={"assignee_id": 5},
    )
    assert r.json()["error"]["code"] == "invalid_assignee"
    r = client.post(f"/tickets/{t['id']}/comments", headers=rita, json={"body": "x", "internal": True})
    assert r.status_code == 403
    assert client.get("/tickets/999", headers=ivy).status_code == 404
