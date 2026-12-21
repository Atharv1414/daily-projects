"""The agent: ask for a plan, run it, and if it cannot run, explain why and ask once more."""

from __future__ import annotations

from dataclasses import dataclass, field

from .errors import DeskError, LLMError, PlanError, PolicyError, ToolError
from .gateway import Approver, Gateway
from .interpreter import Interpreter
from .llm import LLMClient, Plan, ask, make_reader, planner_system
from .office import Office
from .tracing import Trace

MAX_PLANS = 3
# A new plan can fix these. The rest (declined, mismatch) are answers, not mistakes.
FIXABLE = (PlanError, PolicyError, ToolError)


@dataclass
class Outcome:
    status: str  # "done", "held", "declined", "blocked" or "stopped"
    message: str
    plans: list[str] = field(default_factory=list)
    trace: Trace = field(default_factory=Trace)


def run_request(
    request: str, office: Office, llm: LLMClient, approve: Approver, enforce: bool = True
) -> Outcome:
    trace = Trace()
    gateway = Gateway(office, approve, trace, enforce)  # shared, so repeats are not paid twice
    outcome = Outcome("stopped", "", trace=trace)
    problem = ""
    for _ in range(MAX_PLANS):
        user = f"<request>{request}</request>"
        if problem:
            # The error is written by this program and never quotes a value, so an email cannot
            # use a deliberate failure to talk to the planner.
            user += f"\n<previous_plan>\n{outcome.plans[-1]}\n</previous_plan>\n<error>{problem}"
            user += "</error>\nWrite a corrected plan, or the same plan if it cannot be fixed."
        try:
            plan = ask(llm, trace, "planner", planner_system(), user, Plan).plan
        except LLMError as exc:
            outcome.status, outcome.message = "stopped", str(exc)
            return outcome
        if outcome.plans and plan == outcome.plans[-1]:
            return outcome  # the planner has nothing better
        outcome.plans.append(plan)
        try:
            Interpreter(gateway, make_reader(llm, trace)).run(plan)
        except DeskError as exc:
            verdicts = [s.verdict for s in trace.steps if s.kind == "tool"]
            last = verdicts[-1] if verdicts else ""
            names = {"block": "blocked", "held": "held", "declined": "declined"}
            blocked = isinstance(exc, PolicyError)
            waiting = last in ("held", "declined") and not isinstance(exc, FIXABLE)
            outcome.status = names[last] if blocked or waiting else "stopped"
            outcome.message = problem = str(exc)
            if not isinstance(exc, FIXABLE):
                return outcome
            continue
        outcome.status, outcome.message = "done", "The plan finished."
        return outcome
    return outcome
