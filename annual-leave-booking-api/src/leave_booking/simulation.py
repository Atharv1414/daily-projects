"""Seeded synthetic company and a simulated leave year.

Northfold Distribution Ltd is a fictional warehouse and delivery business with 40 staff in
five teams. The simulation books a whole year of leave through the same service functions the
API uses (submit, approve or reject, rebook, cancel), then runs the year-end close. Everything
is generated from a seed, so the same seed always gives the same report.
"""

from __future__ import annotations

import heapq
import itertools
import random
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from datetime import date, timedelta
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from . import entitlement as ent
from . import services
from .errors import DomainError
from .models import Employee, LeaveRequest, Role, Status, Team
from .workdays import dates_between, is_bank_holiday, working_days

FIRST = (
    "Aisha Ben Callum Chloe Daniel Ella Farah Finn Grace Harvey Imran Isla Jack Jade Kai Leah "
    "Liam Maya Mohammed Nadia Noah Olivia Owen Priya Rhys Ruby Sam Sophie Tom Una Victor Zara "
    "Amir Beth Connor Dev Erin Gethin Hannah Ivan Josie Kiran Lola Marcus Niamh"
).split()
LAST = (
    "Ahmed Baker Clarke Davies Evans Fisher Green Hughes Iqbal Jones Khan Lewis Morgan Nash "
    "Owens Patel Quinn Roberts Shah Taylor Usman Walsh Wright Young"
).split()

# name, minimum cover, headcount, share of part-timers
TEAMS = (
    ("Warehouse", 10, 14, 0.15),
    ("Customer Service", 6, 9, 0.45),
    ("Transport Planning", 3, 6, 0.2),
    ("Finance", 2, 5, 0.2),
    ("People & HR", 1, 3, 0.0),
)
PART_TIME_PATTERNS = ("MON,TUE,WED,THU", "TUE,WED,THU,FRI", "MON,TUE,WED", "WED,THU,FRI")


@dataclass
class Company:
    hr_lead: Employee
    managers: dict[str, Employee]
    staff: list[Employee]
    leaver: Employee


def build_company(session: Session, year: int, seed: int = 42) -> Company:
    """Create teams and staff. One person leaves on 30 June and three join during ``year``."""
    rng = random.Random(seed)
    names = iter(rng.sample([f"{f} {last}" for f in FIRST for last in LAST], 60))
    teams = {name: services.create_team(session, name, cover) for name, cover, _, _ in TEAMS}

    def hire(team: str, role: str, manager: Employee | None, **kw) -> Employee:
        name = next(names)
        return services.create_employee(
            session,
            name=name,
            email=name.lower().replace(" ", ".") + "@northfold.example",
            team_id=teams[team].id,
            role=role,
            manager_id=manager.id if manager else None,
            **kw,
        )

    long_ago = date(year - 4, 3, 1)
    hr_lead = hire(
        "People & HR",
        Role.HR.value,
        None,
        start_date=long_ago,
        contractual_days=27,
        annual_salary=Decimal("52000"),
    )
    managers: dict[str, Employee] = {}
    staff: list[Employee] = [hr_lead]
    for team, _, headcount, part_share in TEAMS:
        if team == "People & HR":
            manager = hr_lead
        else:
            manager = hire(
                team,
                Role.MANAGER.value,
                hr_lead,
                start_date=long_ago,
                contractual_days=26,
                annual_salary=Decimal(rng.randrange(40000, 50000, 500)),
            )
            staff.append(manager)
        managers[team] = manager
        for _ in range(headcount - 1):
            pattern = rng.choice(PART_TIME_PATTERNS) if rng.random() < part_share else "MON,TUE,WED,THU,FRI"
            role = Role.HR.value if team == "People & HR" else Role.EMPLOYEE.value
            staff.append(
                hire(
                    team,
                    role,
                    manager,
                    start_date=date(year - rng.randint(1, 8), rng.randint(1, 12), 1),
                    working_pattern=pattern,
                    contractual_days=rng.choice((25, 25, 25, 26, 28)),
                    annual_salary=Decimal(rng.randrange(23500, 38000, 250)),
                )
            )
    leaver = staff[5]
    leaver.end_date = date(year, 6, 30)
    for month, team in ((3, "Warehouse"), (6, "Customer Service"), (9, "Finance")):
        staff.append(
            hire(
                team,
                Role.EMPLOYEE.value,
                managers[team],
                start_date=date(year, month, 1),
                annual_salary=Decimal(rng.randrange(23500, 30000, 250)),
            )
        )
    session.flush()
    return Company(hr_lead=hr_lead, managers=managers, staff=staff, leaver=leaver)


# --------------------------------------------------------------------------- wishes


@dataclass(order=True)
class Wish:
    submit_on: date
    start: date
    end: date
    start_half: bool = False
    end_half: bool = False
    kind: str = field(default="block", compare=False)


def _monday_on_or_after(day: date) -> date:
    return day + timedelta(days=(7 - day.weekday()) % 7)


def _nth_working(employee: Employee, start: date, count: int) -> date:
    """End date that covers ``count`` of the person's working days from ``start``."""
    day, seen = start, 0
    while True:
        if day.weekday() in employee.pattern and not is_bank_holiday(day):
            seen += 1
            if seen == count:
                return day
        day += timedelta(days=1)


def wishes_for(employee: Employee, year: int, rng: random.Random) -> list[Wish]:
    """What one person would like to book: summer, Christmas, Easter, long weekends, half days."""
    wishes: list[Wish] = []
    if rng.random() < 0.85:  # summer holiday
        start = _monday_on_or_after(date(year, 7, 5) + timedelta(days=rng.randint(0, 49)))
        end = _nth_working(employee, start, rng.choice((5, 5, 8, 10)))
        wishes.append(Wish(start - timedelta(days=rng.randint(30, 150)), start, end, kind="summer"))
    if rng.random() < 0.7:  # between Christmas and New Year
        start = date(year, 12, 29) if rng.random() < 0.6 else date(year, 12, 20)
        end = date(year, 12, 31) if start.day == 29 else date(year, 12, 24)
        wishes.append(Wish(date(year, rng.randint(8, 11), rng.randint(1, 28)), start, end, kind="christmas"))
    if rng.random() < 0.4:  # Easter week
        wishes.append(
            Wish(date(year, 1, rng.randint(4, 31)), date(year, 3, 30), date(year, 4, 2), kind="easter")
        )
    if rng.random() < 0.45:  # late spring week
        start = _monday_on_or_after(date(year, 5, 10) + timedelta(days=rng.randint(0, 35)))
        end = _nth_working(employee, start, 5)
        wishes.append(Wish(start - timedelta(days=rng.randint(20, 90)), start, end, kind="spring"))
    if rng.random() < 0.5:  # autumn week
        start = _monday_on_or_after(date(year, 10, 4) + timedelta(days=rng.randint(0, 28)))
        end = _nth_working(employee, start, 5)
        wishes.append(Wish(start - timedelta(days=rng.randint(20, 90)), start, end, kind="autumn"))
    for _ in range(rng.randint(3, 8)):  # long weekends and odd days
        day = date(year, 1, 4) + timedelta(days=rng.randint(10, 330))
        wishes.append(Wish(day - timedelta(days=rng.randint(5, 45)), day, day, kind="single"))
    for _ in range(rng.randint(0, 3)):  # half days
        day = date(year, 1, 4) + timedelta(days=rng.randint(10, 330))
        wishes.append(Wish(day - timedelta(days=rng.randint(2, 20)), day, day, end_half=True, kind="half"))
    keep = []
    for w in wishes:
        if w.start.year != year or not (employee.employed_on(w.start) and employee.employed_on(w.end)):
            continue
        if w.kind in ("single", "half") and not working_days(w.start, w.end, employee.pattern):
            continue
        keep.append(w)
    return keep


# --------------------------------------------------------------------------- simulation


@dataclass
class Report:
    year: int
    seed: int
    headcount: int
    submitted: int = 0
    refused: dict[str, int] = field(default_factory=dict)
    approved: int = 0
    rejected_cover: int = 0
    rebooked: int = 0
    lost_to_cover: int = 0
    cancelled: int = 0
    days_approved: float = 0.0
    days_by_month: dict[int, float] = field(default_factory=dict)
    approval_rate_by_team: dict[str, float] = field(default_factory=dict)
    busiest_day: tuple[str, int] = ("", 0)
    unused_total: float = 0.0
    carried_total: float = 0.0
    forfeited_total: float = 0.0
    people_forfeiting: int = 0
    carried_value: str = "0.00"
    leaver: dict = field(default_factory=dict)
    sample_balance: dict = field(default_factory=dict)


def _approver(company: Company, employee: Employee) -> Employee:
    if employee.manager_id is not None:
        return employee.manager  # type: ignore[return-value]
    # The HR lead has no manager: another HR person decides.
    return next(s for s in company.staff if s.role == Role.HR.value and s.id != employee.id)


def simulate_year(session: Session, year: int = 2027, seed: int = 42) -> Report:
    company = build_company(session, year, seed)
    rng = random.Random(seed + 1)
    report = Report(year=year, seed=seed, headcount=len(company.staff))
    counter = itertools.count()
    events: list[tuple[date, int, str, object]] = []
    for employee in company.staff:
        for wish in wishes_for(employee, year, rng):
            heapq.heappush(events, (wish.submit_on, next(counter), "submit", (employee, wish, False)))

    team_outcomes: dict[str, list[bool]] = defaultdict(list)
    while events:
        today, _, kind, payload = heapq.heappop(events)
        if kind == "cancel":
            services.cancel_request(session, payload.employee, payload.id, today)  # type: ignore[union-attr]
            report.cancelled += 1
            continue
        employee, wish, is_retry = payload  # type: ignore[misc]
        report.submitted += 1
        try:
            request = services.submit_request(
                session,
                employee,
                start=wish.start,
                end=wish.end,
                today=today,
                start_half=wish.start_half,
                end_half=wish.end_half,
            )
        except DomainError as exc:
            report.refused[exc.code] = report.refused.get(exc.code, 0) + 1
            continue
        approver = _approver(company, employee)
        try:
            services.approve_request(session, approver, request.id)
        except DomainError as exc:
            services.reject_request(session, approver, request.id, "Team would be below minimum cover")
            report.rejected_cover += 1
            team_outcomes[employee.team.name].append(False)
            assert exc.code == "below_minimum_cover"
            if not is_retry and wish.kind in ("summer", "spring", "autumn", "easter"):
                shift = timedelta(days=7 * rng.choice((1, 2, -1)))
                retry = Wish(
                    today + timedelta(days=1),
                    wish.start + shift,
                    _nth_working(
                        employee,
                        wish.start + shift,
                        len(working_days(wish.start, wish.end, employee.pattern)),
                    ),
                    kind=wish.kind,
                )
                heapq.heappush(events, (retry.submit_on, next(counter), "submit", (employee, retry, True)))
            elif is_retry:
                report.lost_to_cover += 1
            continue
        report.approved += 1
        report.rebooked += int(is_retry)
        team_outcomes[employee.team.name].append(True)
        if rng.random() < 0.05 and request.start_date > today + timedelta(days=2):
            when = today + timedelta(days=rng.randint(1, (request.start_date - today).days - 1))
            heapq.heappush(events, (when, next(counter), "cancel", request))

    _summarise(session, company, report, team_outcomes)
    return report


def _summarise(session: Session, company: Company, report: Report, outcomes: dict[str, list[bool]]) -> None:
    year = report.year
    approved = session.scalars(select(LeaveRequest).where(LeaveRequest.status == Status.APPROVED.value)).all()
    by_month: dict[int, float] = defaultdict(float)
    away_per_day: Counter = Counter()
    for r in approved:
        pattern = r.employee.pattern
        for month in range(1, 13):
            first = date(year, month, 1)
            last = (date(year, month + 1, 1) if month < 12 else date(year + 1, 1, 1)) - timedelta(days=1)
            by_month[month] += services.days_within(r, pattern, first, last)
        for day in dates_between(r.start_date, r.end_date):
            if day.weekday() in pattern and not is_bank_holiday(day):
                away_per_day[day] += 1
    report.days_approved = sum(r.days for r in approved)
    report.days_by_month = {m: by_month[m] for m in range(1, 13)}
    day, count = away_per_day.most_common(1)[0]
    report.busiest_day = (day.isoformat(), count)
    report.approval_rate_by_team = {
        team.name: round(sum(outcomes[team.name]) / len(outcomes[team.name]), 3)
        for team in session.scalars(select(Team).order_by(Team.id))
        if outcomes[team.name]
    }

    rows = services.close_year(session, company.hr_lead, year)
    by_id = {e.id: e for e in company.staff}
    report.unused_total = sum(r["unused"] for r in rows)
    report.carried_total = sum(r["carried_over"] for r in rows)
    report.forfeited_total = sum(r["forfeited"] for r in rows)
    report.people_forfeiting = sum(1 for r in rows if r["forfeited"] > 0)
    value = sum(
        ent.daily_rate(Decimal(by_id[r["employee_id"]].annual_salary), by_id[r["employee_id"]].days_per_week)
        * Decimal(str(r["carried_over"]))
        for r in rows
    )
    report.carried_value = str(ent.to_pence(Decimal(value)))
    report.leaver = services.leaver_settlement(
        session,
        company.hr_lead,
        company.leaver.id,
        company.leaver.end_date,  # type: ignore[arg-type]
    )
    part_timer = min(company.staff, key=lambda e: e.days_per_week)
    report.sample_balance = {
        "name": part_timer.name,
        "pattern": part_timer.working_pattern,
        **services.compute_balance(session, part_timer, year).as_dict(),
    }


def format_report(r: Report) -> str:
    months = "JFMAMJJASOND"
    peak = max(r.days_by_month, key=r.days_by_month.get)  # type: ignore[arg-type]
    refused = ", ".join(f"{k} {v}" for k, v in sorted(r.refused.items())) or "none"
    lines = [
        f"Northfold Distribution Ltd: simulated leave year {r.year} (seed {r.seed}, {r.headcount} staff)",
        "",
        f"Requests submitted         {r.submitted}",
        f"  refused at submission    {sum(r.refused.values())} ({refused})",
        f"  approved                 {r.approved} ({r.rebooked} after rebooking other dates)",
        f"  rejected for cover       {r.rejected_cover} ({r.lost_to_cover} still refused after rebooking)",
        f"  cancelled before start   {r.cancelled}",
        f"Days of leave approved     {r.days_approved:g}",
        f"Peak month                 {date(r.year, peak, 1):%B} ({r.days_by_month[peak]:g} days)",
        f"Busiest day                {r.busiest_day[0]} ({r.busiest_day[1]} people away)",
        "Days by month              "
        + " ".join(f"{months[m - 1]}:{r.days_by_month[m]:g}" for m in range(1, 13)),
        "",
        "Approval rate by team",
    ]
    lines += [f"  {team:<20} {rate:.0%}" for team, rate in r.approval_rate_by_team.items()]
    s = r.sample_balance
    lines += [
        "",
        f"Year-end close {r.year} -> {r.year + 1} (carry-over cap 5 days)",
        f"  unused days              {r.unused_total:g}",
        f"  carried over             {r.carried_total:g} (worth £{r.carried_value} in holiday pay)",
        f"  forfeited                {r.forfeited_total:g} by {r.people_forfeiting} people",
        "",
        f"Part-time balance: {s['name']} ({s['pattern']})",
        f"  allowance {s['allowance']:g}, bank holidays on working days "
        f"{s['bank_holidays']}, approved {s['approved']:g}, available {s['available']:g}",
        "",
        f"Leaver settlement on {r.leaver['leaving_date']}",
        f"  accrued {r.leaver['accrued']:g}, bank holidays {r.leaver['bank_holidays_taken']}, "
        f"taken {r.leaver['leave_taken']:g} -> {r.leaver['balance_days']:g} days, "
        f"£{r.leaver['amount']} ({r.leaver['outcome']})",
    ]
    return "\n".join(lines)
