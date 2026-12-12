"""Seeded discrete-event simulation of a month on a service desk.

It drives the real service layer, in time order, with a synthetic company ("Harbourside Logistics",
fictional): about 40 staff raising tickets, 8 agents in 4 teams, out-of-hours incidents, customers who
take a while to reply, and the Christmas bank holidays. The output is the same SLA and workload report
that ``GET /reports/sla`` and ``GET /reports/workload`` return, so the README numbers are reproducible.
"""

from __future__ import annotations

import heapq
import itertools
import random
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo

from sqlalchemy.orm import Session

from . import reports, services, sla
from .business_hours import UTC
from .config import Settings
from .database import init_db, make_engine, make_session_factory
from .models import Ticket, User
from .security import hash_password

LONDON = ZoneInfo("Europe/London")

AGENTS = {
    "desktop": ["Priya Shah", "Tom Fletcher", "Grace Okafor"],
    "applications": ["Daniel Reyes", "Hannah Webb"],
    "identity": ["Owen Price"],
    "network": ["Aisha Rahman", "Callum Doyle"],
}
FIRST_NAMES = ["Amelia", "Jack", "Isla", "Noah", "Ava", "Leo", "Mia", "Oscar", "Freya", "Arthur"]
LAST_NAMES = ["Hughes", "Patel", "Murphy", "Evans", "Clarke", "Khan", "Bennett", "Lewis"]

SUBJECTS = {
    "access": [
        "Locked out after password expiry",
        "MFA prompt not arriving",
        "Need access to finance share",
        "New starter account set-up",
        "VPN certificate rejected",
    ],
    "hardware": [
        "Laptop will not boot",
        "Docking station drops monitors",
        "Warehouse scanner battery fault",
        "Printer jamming on label stock",
        "Replacement headset needed",
    ],
    "software": [
        "WMS crashes on pick confirmation",
        "Excel add-in missing after update",
        "Payroll export shows wrong period",
        "Teams meetings freeze",
        "CRM search is slow",
    ],
    "network": [
        "Depot Wi-Fi dropping",
        "Site-to-site link down at Felixstowe",
        "Slow internet in Leeds office",
        "Cannot reach the label printer over the LAN",
    ],
}
CATEGORY_WEIGHTS = {"access": 0.36, "hardware": 0.24, "software": 0.28, "network": 0.12}
LEVEL_WEIGHTS = {"impact": (0.08, 0.30, 0.62), "urgency": (0.12, 0.38, 0.50)}

#: Typical hands-on working minutes to first reply and to fix, by priority, before load effects.
RESPONSE_MINUTES = {"P1": 5, "P2": 20, "P3": 60, "P4": 140}
FIX_MINUTES = {"P1": 80, "P2": 180, "P3": 450, "P4": 750}


@dataclass
class SimulationResult:
    now: datetime
    tickets: int
    sla: dict
    workload: list[dict]
    closed_by_auto_close: int
    category_breaches: dict[str, tuple[int, int]] = field(default_factory=dict)


def _pick(rng: random.Random, weights: dict[str, float]) -> str:
    return rng.choices(list(weights), weights=list(weights.values()))[0]


def _level(rng: random.Random, kind: str) -> str:
    return rng.choices(["high", "medium", "low"], weights=LEVEL_WEIGHTS[kind])[0]


def _arrival_times(rng: random.Random, start: date, end: date, n: int) -> list[datetime]:
    """Ticket arrivals: 90% in office hours with a mid-morning peak, 10% out of hours."""
    days = [
        d for d in (start + timedelta(i) for i in range((end - start).days)) if sla.BUSINESS.is_working_day(d)
    ]
    out = []
    for _ in range(n):
        day = rng.choice(days)
        if rng.random() < 0.9:
            minute = int(rng.triangular(9 * 60, 17.5 * 60, 10.5 * 60))
        else:
            minute = rng.choice([rng.randint(0, 9 * 60 - 1), rng.randint(int(17.5 * 60), 24 * 60 - 1)])
        local = datetime.combine(day, time(minute // 60, minute % 60), tzinfo=LONDON)
        out.append(local.astimezone(UTC))
    return sorted(out)


def _seed_people(session: Session, now: datetime, rng: random.Random) -> tuple[list[User], User]:
    shared_hash = hash_password("demo-password-123", iterations=1_000)
    admin = services.register_user(
        session,
        email="admin@harbourside.co.uk",
        name="Service Desk Manager",
        password="",
        role="admin",
        now=now,
        password_hash=shared_hash,
    )
    for team, names in AGENTS.items():
        for name in names:
            services.register_user(
                session,
                email=f"{name.split()[0].lower()}@harbourside.co.uk",
                name=name,
                password="",
                role="agent",
                team=team,
                now=now,
                password_hash=shared_hash,
            )
    requesters = []
    for i, (first, last) in enumerate(itertools.product(FIRST_NAMES, LAST_NAMES)):
        if i >= 40:
            break
        requesters.append(
            services.register_user(
                session,
                email=f"{first}.{last}{i}@harbourside.co.uk".lower(),
                name=f"{first} {last}",
                password="",
                now=now,
                password_hash=shared_hash,
            )
        )
    return requesters, admin


def run_simulation(
    seed: int = 7,
    tickets: int = 420,
    start: date = date(2026, 11, 30),
    end: date = date(2026, 12, 24),
    now: datetime | None = None,
    database_url: str = "sqlite://",
) -> SimulationResult:
    """Simulate ``tickets`` arrivals between ``start`` and ``end`` and report as at ``now``."""
    rng = random.Random(seed)
    now = now or datetime(2026, 12, 29, 12, 0, tzinfo=LONDON).astimezone(UTC)
    engine = make_engine(database_url)
    init_db(engine)
    session = make_session_factory(engine)()
    setup_time = datetime.combine(start, time(8, 0), tzinfo=LONDON).astimezone(UTC)
    requesters, _admin = _seed_people(session, setup_time, rng)
    agents = {u.id: u for u in session.query(User).filter(User.role == "agent")}

    queue: list[tuple[datetime, int, Callable[[datetime], None]]] = []
    counter = itertools.count()

    def schedule(at: datetime, action: Callable[[datetime], None]) -> None:
        if at <= now:
            heapq.heappush(queue, (at, next(counter), action))

    def work_calendar(ticket: Ticket):
        return sla.ALWAYS_OPEN if ticket.priority == "P1" else sla.BUSINESS

    def load_factor(ticket: Ticket) -> float:
        if ticket.assignee_id is None:
            return 1.0
        return 1.0 + 0.04 * services.open_ticket_count(session, ticket.assignee_id)

    def later(ticket: Ticket, at: datetime, base: float, calendar=None) -> datetime:
        minutes = rng.lognormvariate(0, 0.6) * base * load_factor(ticket)
        return (calendar or work_calendar(ticket)).add_minutes(at, minutes)

    def agent_of(ticket: Ticket) -> User:
        return agents[ticket.assignee_id]

    def create(at: datetime) -> None:
        category = _pick(rng, CATEGORY_WEIGHTS)
        ticket = services.create_ticket(
            session,
            rng.choice(requesters),
            subject=rng.choice(SUBJECTS[category]),
            description="Raised through the self-service portal.",
            category=category,
            impact=_level(rng, "impact"),
            urgency=_level(rng, "urgency"),
            now=at,
        )
        tid = ticket.id
        schedule(later(ticket, at, RESPONSE_MINUTES[ticket.priority]), lambda t: respond(tid, t))

    def respond(tid: int, at: datetime) -> None:
        ticket = session.get(Ticket, tid)
        services.add_comment(
            session, agent_of(ticket), ticket, body="Looking into this now.", internal=False, now=at
        )
        if rng.random() < 0.3 and ticket.priority != "P1":
            schedule(sla.BUSINESS.add_minutes(at, rng.uniform(10, 60)), lambda t: ask_customer(tid, t))
        else:
            schedule(later(ticket, at, FIX_MINUTES[ticket.priority]), lambda t: resolve(tid, t))

    def ask_customer(tid: int, at: datetime) -> None:
        ticket = session.get(Ticket, tid)
        services.transition(
            session,
            agent_of(ticket),
            ticket,
            target="pending_customer",
            expected_version=ticket.version,
            now=at,
        )
        if rng.random() < 0.9:
            reply_at = sla.BUSINESS.add_minutes(at, rng.lognormvariate(0, 0.8) * 420)
            schedule(reply_at, lambda t: customer_replies(tid, t))

    def customer_replies(tid: int, at: datetime) -> None:
        ticket = session.get(Ticket, tid)
        services.add_comment(
            session, ticket.requester, ticket, body="Here are the details.", internal=False, now=at
        )
        schedule(later(ticket, at, FIX_MINUTES[ticket.priority] * 0.6), lambda t: resolve(tid, t))

    def resolve(tid: int, at: datetime) -> None:
        ticket = session.get(Ticket, tid)
        services.transition(
            session,
            agent_of(ticket),
            ticket,
            target="resolved",
            note="Fixed and tested.",
            expected_version=ticket.version,
            now=at,
        )
        if rng.random() < 0.08:
            schedule(sla.BUSINESS.add_minutes(at, rng.uniform(60, 900)), lambda t: reopen(tid, t))

    def reopen(tid: int, at: datetime) -> None:
        ticket = session.get(Ticket, tid)
        if ticket.status != "resolved":
            return
        services.transition(
            session, ticket.requester, ticket, target="open", expected_version=ticket.version, now=at
        )
        schedule(later(ticket, at, FIX_MINUTES[ticket.priority] * 0.4), lambda t: resolve(tid, t))

    for arrival in _arrival_times(rng, start, end, tickets):
        schedule(arrival, create)
    while queue:
        at, _, action = heapq.heappop(queue)
        action(at)
    closed = services.auto_close(session, now)
    session.commit()

    category_breaches: dict[str, tuple[int, int]] = {}
    for category in CATEGORY_WEIGHTS:
        items = session.query(Ticket).filter(Ticket.category == category).all()
        category_breaches[category] = (sum(sla.is_breached(t, now) for t in items), len(items))

    result = SimulationResult(
        now=now,
        tickets=session.query(Ticket).count(),
        sla=reports.sla_report(session, now),
        workload=reports.team_workload(session, now),
        closed_by_auto_close=len(closed),
        category_breaches=category_breaches,
    )
    session.close()
    engine.dispose()
    return result


def _fmt(value) -> str:
    if value is None:
        return "-"
    return f"{value:g}" if isinstance(value, float) else str(value)


def format_report(result: SimulationResult) -> str:
    """Plain-text report, as printed by ``helpdesk-api demo``."""
    lines = [
        f"Harbourside Logistics service desk: {result.tickets} tickets raised 30 Nov - 24 Dec 2026",
        f"Report as at {result.now.astimezone(LONDON):%a %d %b %Y %H:%M} (Europe/London)",
        "",
        "SLA compliance by priority",
        f"{'Pri':<4} {'Target':<22} {'Tickets':>7} {'Resp met':>9} {'Resol met':>10} {'Median h':>9} "
        f"{'Open late':>9} {'Reopened':>8}",
    ]
    for row in [*result.sla["rows"], result.sla["overall"]]:
        lines.append(
            f"{row['priority']:<4} {row['target']:<22} {row['tickets']:>7} "
            f"{_fmt(row['response_met_pct']):>8}% "
            f"{_fmt(row['resolution_met_pct']):>9}% {_fmt(row['median_hours_to_resolve']):>9} "
            f"{row['open_breached']:>9} {row['reopened']:>8}"
        )
    lines += ["", "Breaches by category (response or resolution)"]
    for category, (breached, total) in result.category_breaches.items():
        lines.append(f"  {category:<9} {breached:>3} of {total:<3} ({100 * breached / total:.0f}%)")
    lines += [
        "",
        "Open workload by team",
        f"{'Team':<13} {'Agents':>6} {'Open':>5} {'Waiting':>8} {'Late':>5} {'At risk':>8} {'Per agent':>10}",
    ]
    for row in result.workload:
        lines.append(
            f"{row['team']:<13} {row['agents']:>6} {row['open']:>5} {row['pending_customer']:>8} "
            f"{row['breached']:>5} {row['at_risk']:>8} {_fmt(row['per_agent']):>10}"
        )
    lines += ["", f"Auto-closed after the 5-business-day reopen window: {result.closed_by_auto_close}"]
    return "\n".join(lines)


def demo_settings() -> Settings:
    return Settings(
        database_url="sqlite://",
        jwt_secret="demo-secret-not-for-production-use-0001",
        password_iterations=1_000,
        token_ttl_minutes=7 * 24 * 60,
    )
