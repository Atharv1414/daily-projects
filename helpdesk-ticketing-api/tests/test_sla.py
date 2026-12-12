from types import SimpleNamespace

import pytest
from conftest import LONDON, london

from helpdesk_api import sla
from helpdesk_api.workflow import can_transition, requester_may


@pytest.mark.parametrize(
    ("impact", "urgency", "expected"),
    [("high", "high", "P1"), ("high", "medium", "P2"), ("medium", "medium", "P3"), ("low", "low", "P4")],
)
def test_priority_matrix(impact, urgency, expected):
    assert sla.priority_for(impact, urgency) == expected


def test_unknown_level_is_rejected():
    with pytest.raises(ValueError):
        sla.priority_for("critical", "high")


def test_p1_runs_24x7_and_p3_runs_in_business_hours():
    friday_5pm = london(2026, 12, 11, 17, 0)
    p1_response, p1_resolution = sla.due_dates(friday_5pm, "P1")
    assert p1_response.astimezone(LONDON) == london(2026, 12, 11, 17, 15)
    assert p1_resolution.astimezone(LONDON) == london(2026, 12, 11, 21, 0)
    p3_response, _ = sla.due_dates(friday_5pm, "P3")
    assert p3_response.astimezone(LONDON) == london(2026, 12, 14, 12, 30)


def _ticket(**kw):
    created = london(2026, 12, 7, 10, 0)
    response_due, resolution_due = sla.due_dates(created, "P2")
    base = dict(
        priority="P2",
        created_at=created,
        response_due_at=response_due,
        resolution_due_at=resolution_due,
        first_response_at=None,
        resolved_at=None,
        paused_at=None,
        paused_business_minutes=0.0,
        paused_clock_minutes=0.0,
    )
    return SimpleNamespace(**{**base, **kw})


def test_statuses_through_a_tickets_life():
    t = _ticket()
    assert sla.response_status(t, london(2026, 12, 7, 10, 30)) == "pending"
    assert sla.response_status(t, london(2026, 12, 7, 11, 30)) == "breached"
    assert sla.resolution_status(t, london(2026, 12, 7, 11, 0)) == "on_track"
    assert sla.resolution_status(t, london(2026, 12, 7, 16, 30)) == "at_risk"  # 90 of 480 minutes left
    assert sla.resolution_status(t, london(2026, 12, 8, 11, 0)) == "breached"
    assert sla.resolution_remaining_minutes(t, london(2026, 12, 8, 11, 0)) == -90
    assert sla.is_breached(t, london(2026, 12, 7, 12, 0))


def test_met_paused_and_late_pause():
    assert (
        sla.response_status(_ticket(first_response_at=london(2026, 12, 7, 10, 20)), london(2026, 12, 9))
        == "met"
    )
    assert (
        sla.resolution_status(_ticket(resolved_at=london(2026, 12, 7, 15, 0)), london(2026, 12, 9)) == "met"
    )
    paused = _ticket(paused_at=london(2026, 12, 7, 12, 0))
    assert sla.resolution_status(paused, london(2026, 12, 20)) == "paused"
    assert sla.resolution_remaining_minutes(paused, london(2026, 12, 20)) is None
    late = _ticket(paused_at=london(2026, 12, 9, 12, 0))
    assert sla.resolution_status(late, london(2026, 12, 20)) == "breached"


def test_state_machine():
    assert can_transition("open", "pending_customer")
    assert not can_transition("new", "resolved")
    assert not can_transition("closed", "open")
    assert requester_may("resolved", "open")
    assert not requester_may("open", "resolved")
