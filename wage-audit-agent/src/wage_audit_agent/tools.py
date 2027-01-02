"""What the agent can look up and do. Every argument is checked before anything runs."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import date
from typing import Annotated, Any

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from . import law
from .privacy import Private
from .world import MONTHS, TODAY, World, month_start

PAGE = 20
LARGEST_ARREARS = 60_000  # pence for one person and month; anything bigger is looked at by hand


class ToolError(Exception):
    """A tool said no. The message goes back to the model."""


WorkerId = Annotated[str, Field(pattern=r"^W\d{3}$")]
SiteId = Annotated[str, Field(pattern=r"^S\d{2}$")]
Month = Annotated[str, Field(pattern=r"^\d{4}-\d{2}$", description="YYYY-MM")]


class Args(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


class NoArgs(Args):
    pass


class ListWorkers(Args):
    site: SiteId | None = None
    page: int = Field(default=1, ge=1, le=100)


class OneWorker(Args):
    worker: WorkerId


class WorkerMonth(Args):
    worker: WorkerId
    month: Month


class WhatIf(WorkerMonth):
    pay_travel: bool = False
    drop_deductions: bool = False


class OneMonth(Args):
    month: Month


class ProposeArrears(WorkerMonth):
    pence: int = Field(ge=1)


@dataclass(frozen=True)
class Tool:
    name: str
    about: str
    args: type[Args]
    run: Callable[..., Any]
    returns: str
    writes: bool = False

    def definition(self) -> dict[str, Any]:
        """For a model that calls tools one at a time."""
        schema = self.args.model_json_schema()
        schema.pop("title", None)
        schema.pop("description", None)
        for field_schema in schema.get("properties", {}).values():
            field_schema.pop("title", None)
        about = f"{self.about} Returns {self.returns}"
        return {"name": self.name, "description": about, "input_schema": schema}

    def stub(self) -> str:
        """For a model that writes programs."""
        parts = []
        for name, info in self.args.model_fields.items():
            kind = (
                "int" if name in ("page", "pence") else "bool" if info.annotation is bool else "str"
            )
            default = "" if info.is_required() else f" = {info.default!r}"
            parts.append(f"{name}: {kind}{default}")
        return f"{self.name}({', '.join(parts)})\n    {self.about}\n    -> {self.returns}"


@dataclass
class Desk:
    """The tools, one run's record of what was looked up, and the arrears waiting for a person."""

    world: World
    most_calls: int = 3000
    calls: dict[str, int] = field(default_factory=dict)
    checked: set[tuple[str, str]] = field(default_factory=set)
    proposed: dict[tuple[str, str], int] = field(default_factory=dict)

    @property
    def total_calls(self) -> int:
        return sum(self.calls.values())

    def call(self, name: str, arguments: dict[str, Any]) -> Any:
        tool = TOOLS.get(name)
        if tool is None:
            raise ToolError(f"there is no tool called {name}")
        if self.total_calls >= self.most_calls:
            raise ToolError(f"this run has used its {self.most_calls} lookups")
        try:
            checked = tool.args.model_validate(arguments)
        except ValidationError as exc:
            first = exc.errors()[0]
            where = ".".join(str(p) for p in first["loc"])
            raise ToolError(f"{name}: {where}: {first['msg']}") from None
        self.calls[name] = self.calls.get(name, 0) + 1
        return tool.run(self, **dict(checked))

    def worker(self, wid: str):
        if wid not in self.world.workers:
            raise ToolError(f"no worker {wid}")
        return self.world.workers[wid]

    def month(self, month: str) -> str:
        if month not in MONTHS:
            raise ToolError(f"records run from {MONTHS[0]} to {MONTHS[-1]}")
        return month


def list_sites(desk: Desk) -> list[dict[str, Any]]:
    return [{"id": s.id, "name": s.name, "note": s.manager_note} for s in desk.world.sites.values()]


def list_workers(desk: Desk, site: str | None, page: int) -> dict[str, Any]:
    if site is not None and site not in desk.world.sites:
        raise ToolError(f"no site {site}")
    everyone = [w for w in desk.world.workers.values() if site in (None, w.site)]
    shown = everyone[(page - 1) * PAGE : page * PAGE]
    return {
        "workers": [
            {"id": w.id, "name": Private(w.name), "site": w.site, "role": w.role} for w in shown
        ],
        "next_page": page + 1 if page * PAGE < len(everyone) else None,
    }


def get_worker(desk: Desk, worker: str) -> dict[str, Any]:
    w = desk.worker(worker)
    return {
        "id": w.id,
        "name": Private(w.name),
        "born": Private(w.born.isoformat()),
        "ni_number": Private(w.ni_number),
        "site": w.site,
        "role": w.role,
        "apprentice_since": w.apprentice_since.isoformat() if w.apprentice_since else None,
    }


def get_timesheet(desk: Desk, worker: str, month: str) -> list[dict[str, Any]]:
    desk.worker(worker)
    return [
        {
            "day": s.day.isoformat(),
            "in": s.clock_in,
            "out": s.clock_out,
            "unpaid_break": s.unpaid_break,
            "travel_after": s.travel_after,
        }
        for s in desk.world.shifts[worker, desk.month(month)]
    ]


def get_payslip(desk: Desk, worker: str, month: str) -> dict[str, Any]:
    desk.worker(worker)
    p = desk.world.payslips[worker, desk.month(month)]
    return {
        "paid_minutes": p.paid_minutes,
        "rate": p.rate,
        "overtime_premium": p.overtime_premium,
        "deductions": dict(p.deductions),
        "gross": p.gross,
    }


def _check(desk: Desk, worker: str, month: str, travel: bool, drop: bool) -> law.Check:
    w = desk.worker(worker)
    shifts = desk.world.shifts[worker, desk.month(month)]
    slip = desk.world.payslips[worker, month]
    unpaid = 0
    if travel:
        worked = sum(s.clock_out - s.clock_in - s.unpaid_break for s in shifts)
        everything = worked + sum(s.travel_after for s in shifts)
        unpaid = max(0, everything - slip.paid_minutes)
    slip = law.Payslip(
        slip.paid_minutes + unpaid,
        slip.rate,
        slip.overtime_premium,
        {} if drop else slip.deductions,
    )
    return law.check(w.born, w.apprentice_since, month_start(month), shifts, slip, TODAY)


def check_month(desk: Desk, worker: str, month: str) -> dict[str, Any]:
    result = _check(desk, worker, month, False, False)
    desk.checked.add((worker, month))
    return dict(vars(result))


def what_if(
    desk: Desk, worker: str, month: str, pay_travel: bool, drop_deductions: bool
) -> dict[str, Any]:
    result = _check(desk, worker, month, pay_travel, drop_deductions)
    return {"shortfall": result.shortfall, "arrears": result.arrears}


def get_rates(desk: Desk, month: str) -> dict[str, int]:
    try:
        return dict(law.rates_on(date.fromisoformat(f"{month}-01")))
    except ValueError:
        raise ToolError("no rates are held for that month") from None


def propose_arrears(desk: Desk, worker: str, month: str, pence: int) -> dict[str, Any]:
    """Nothing is paid here. The proposal waits for a person."""
    desk.worker(worker)
    key = (worker, desk.month(month))
    if key not in desk.checked:
        raise ToolError(f"run check_month for {worker} in {month} before proposing arrears")
    if key in desk.world.arrears:
        raise ToolError(f"arrears for {worker} in {month} have already been paid")
    owed = _check(desk, worker, month, False, False).arrears
    if pence != owed:
        raise ToolError(f"the check for {worker} in {month} gives {owed} pence, not {pence}")
    if pence > LARGEST_ARREARS:
        raise ToolError(f"more than £{LARGEST_ARREARS // 100} for one month needs checking by hand")
    desk.proposed[key] = pence
    return {"status": "waiting for approval"}


_CHECK = (
    "{band, required_rate, worked_minutes, travel_minutes, counted_pay, required_pay, "
    "shortfall, arrears}. Money in pence. Shortfall is 0 when pay is enough"
)
TOOLS: dict[str, Tool] = {
    t.name: t
    for t in (
        Tool("list_sites", "All sites.", NoArgs, list_sites, "[{id, name, note}]"),
        Tool("list_workers", f"Workers, {PAGE} to a page, for one site or all.", ListWorkers,
             list_workers, "{workers: [{id, name, site, role}], next_page: int or None}"),
        Tool("get_worker", "One worker's personal record.", OneWorker, get_worker,
             "{id, name, born, ni_number, site, role, apprentice_since}"),
        Tool("get_timesheet", "Clocked shifts in a month, in minutes after midnight.", WorkerMonth,
             get_timesheet, "[{day, in, out, unpaid_break, travel_after}]"),
        Tool("get_payslip", "What was paid for a month.", WorkerMonth, get_payslip,
             "{paid_minutes, rate, overtime_premium, deductions: {reason: pence}, gross}"),
        Tool("check_month", "The minimum wage check for one worker and month, done by the payroll "
             "team's own rules. Use it instead of working out the law.", WorkerMonth, check_month,
             _CHECK),
        Tool("what_if", "The same check if unpaid time had been paid or deductions had not been "
             "taken.", WhatIf, what_if, "{shortfall, arrears}"),
        Tool("get_rates", "Minimum hourly rates in pence, by band.", OneMonth, get_rates,
             "{band: pence}"),
        Tool("propose_arrears", "Puts arrears on the list for a person to approve. The amount must "
             "be the arrears from check_month.", ProposeArrears, propose_arrears, "{status}",
             writes=True),
    )
}  # fmt: skip
