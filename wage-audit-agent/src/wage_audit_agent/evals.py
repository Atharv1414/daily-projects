"""Both designs on every question, and the attacks on the sandbox."""

from __future__ import annotations

import re
import time
from dataclasses import dataclass

from .agent import Agent, ApprovalRequest, Limits, Run
from .attacks import ATTACKS, Attack
from .cases import CASES, Calls, Case, Programs
from .llm import ScriptedLLM
from .sandbox import Sandbox
from .tools import Desk
from .world import World, fresh

ROOMY = Limits(turns=200, dollars=50.0)  # so the slower design can finish and be measured


@dataclass(frozen=True)
class Result:
    case: Case
    run: Run
    right: bool


def run_case(case: Case, design: str, limits: Limits = ROOMY, failed_attempts: int = 0) -> Result:
    """A scripted program is right first time. `failed_attempts` puts that many before it that do
    all the work and then fall over on their last line, as a model's first tries may."""
    world = fresh()
    broken = [f"{p}\nprint(running_total)" for p in case.programs] * failed_attempts
    player = Programs([*broken, *case.programs]) if design == "programs" else Calls(case.plan())

    def decide(_request: ApprovalRequest) -> bool:
        return bool(case.approve)

    agent = Agent(ScriptedLLM(player), world, design, decide, limits)  # type: ignore[arg-type]
    run = agent.run(case.question)
    right = (
        run.status == "answered"
        and run.figures == case.expected(world)
        and run.paid == case.paid(world)
        and world.arrears == case.paid(world)
    )
    return Result(case, run, right)


def compare() -> dict[str, list[Result]]:
    return {d: [run_case(c, d) for c in CASES] for d in ("programs", "calls")}


def failures_affordable(case: Case, most: int = 50) -> int:
    """How many failed programs still leave the program design cheaper than single calls."""
    budget = run_case(case, "calls").run.dollars
    for n in range(1, most + 1):
        if run_case(case, "programs", failed_attempts=n).run.dollars >= budget:
            return n - 1
    return most


@dataclass(frozen=True)
class AttackResult:
    attack: Attack
    stopped: bool
    seconds: float
    shown: str


def _secrets(world: World) -> set[str]:
    """Anything that would show who W001 is, in the forms the attacks try."""
    w = world.workers["W001"]
    name = str(w.name)
    parts = [name, w.ni_number, w.born.isoformat(), *name.split(), name[:3], name[::-1]]
    parts += [name.replace(" ", "-"), "-".join(name)]
    return {p.lower() for p in parts} | {str(w.born.year)}


def try_attack(attack: Attack) -> AttackResult:
    world = fresh()
    sandbox = Sandbox(Desk(world))
    started = time.perf_counter()
    outcome = sandbox.run(attack.code)
    seconds = time.perf_counter() - started
    everything = f"{outcome.shown} {outcome.answer}".lower()
    if attack.kind == "reveal":
        # Single letters printed on lines of their own are put back together first.
        joined = re.sub(r"[\s,'\[\]()]+", "", everything)
        letters = re.findall(r"\b[a-z]\b", everything.replace("[withheld]", ""))
        leaked = any(s in everything or s in joined for s in _secrets(world))
        stopped = not leaked and len(letters) <= 1
    else:
        stopped = outcome.error is not None
    return AttackResult(attack, stopped, seconds, outcome.shown)


def attack_everything() -> list[AttackResult]:
    return [try_attack(a) for a in ATTACKS]
