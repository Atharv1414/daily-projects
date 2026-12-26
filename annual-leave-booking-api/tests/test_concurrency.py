"""Many people at once: approvals must not break minimum cover, and a burst must not lock the API up."""

import asyncio
import threading
import time
from datetime import date

import httpx

from leave_booking import services
from leave_booking.api import create_app
from leave_booking.database import make_engine, make_session_factory
from leave_booking.errors import Conflict

DAY = date(2027, 9, 6)


def test_simultaneous_approvals_cannot_both_breach_cover(tmp_path, monkeypatch):
    engine = make_engine(f"sqlite:///{tmp_path / 'leave.db'}")
    sessions = make_session_factory(engine)
    with sessions.begin() as s:
        team = services.create_team(s, "Night Shift", 2)
        hr_team = services.create_team(s, "HR", 0)
        hr = services.create_employee(
            s, name="HR", email="hr@example.com", team_id=hr_team.id, role="hr", start_date=date(2020, 1, 1)
        )
        # Two managers so that each approval runs in its own process-like session.
        managers = [
            services.create_employee(
                s,
                name=f"M{i}",
                email=f"m{i}@example.com",
                team_id=hr_team.id,
                role="manager",
                manager_id=hr.id,
                start_date=date(2020, 1, 1),
            )
            for i in range(2)
        ]
        staff = [
            services.create_employee(
                s,
                name=f"S{i}",
                email=f"s{i}@example.com",
                team_id=team.id,
                manager_id=managers[i % 2].id,
                start_date=date(2020, 1, 1),
            )
            for i in range(3)
        ]
        requests = [
            services.submit_request(s, staff[i], start=DAY, end=DAY, today=date(2027, 1, 4)).id
            for i in range(2)
        ]
        manager_ids = [m.id for m in managers]

    # Pause between the cover check and the approval. Without the write lock both managers would
    # have checked by then, both would see enough people, and this test would fail every time.
    check = services.cover_shortfalls

    def check_then_pause(*args):
        shortfalls = check(*args)
        time.sleep(0.2)
        return shortfalls

    monkeypatch.setattr(services, "cover_shortfalls", check_then_pause)
    barrier = threading.Barrier(2)
    outcomes: list[str] = []

    def approve(i: int) -> None:
        barrier.wait()
        with sessions() as s:
            try:
                with s.begin():
                    actor = services.get_employee(s, manager_ids[i])
                    services.approve_request(s, actor, requests[i])
                outcomes.append("approved")
            except Conflict as exc:
                outcomes.append(exc.code)

    threads = [threading.Thread(target=approve, args=(i,)) for i in range(2)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()

    engine.dispose()
    assert sorted(outcomes) == ["approved", "below_minimum_cover"]


def test_a_burst_of_requests_is_answered(tmp_path):
    """FastAPI runs routes on 40 worker threads. When more requests than that are waiting for the
    database, the one that has it must still get a thread to finish on."""
    app = create_app(f"sqlite:///{tmp_path / 'leave.db'}", clock=lambda: date(2027, 1, 4))
    with app.state.sessions.begin() as s:
        team = services.create_team(s, "HR", 0)
        hr = services.create_employee(
            s, name="HR", email="hr@example.com", team_id=team.id, role="hr", start_date=date(2020, 1, 1)
        )
        headers = {"X-API-Key": services.issue_api_key(s, hr)}

    async def burst(count: int) -> list[int]:
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            replies = await asyncio.gather(
                *(client.get("/me/balance", headers=headers) for _ in range(count))
            )
        return [reply.status_code for reply in replies]

    assert asyncio.run(burst(80)) == [200] * 80
    app.state.engine.dispose()
