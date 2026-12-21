"""The only door between a plan and the world: input check, policy, approval, action, trace."""

from __future__ import annotations

import json
from collections.abc import Callable
from dataclasses import dataclass, field

from .errors import Declined, PolicyError, ToolError
from .labels import PLAN, Label, Labelled, full_label, plain
from .office import Office
from .policy import Verdict, decide
from .tools import TOOLS, check_input
from .tracing import Trace

MAX_CALLS = 60
ALWAYS_ASK = {"create_payment"}


@dataclass(frozen=True)
class Request:
    """What the approver sees: the action, any warnings, and where each part came from."""

    tool: str
    values: dict[str, object]
    warnings: tuple[str, ...]
    origins: dict[str, list[str]]


Approver = Callable[[Request], bool]


@dataclass
class Gateway:
    office: Office
    approve: Approver
    trace: Trace = field(default_factory=Trace)
    enforce: bool = True  # off only in the ablation
    calls: int = 0
    done: dict[str, Labelled] = field(default_factory=dict)

    def call(self, name: str, args: dict[str, Labelled], context: Label = PLAN) -> Labelled:
        tool = TOOLS.get(name)
        if tool is None:
            raise ToolError("there is no such tool")
        self.calls += 1
        if self.calls > MAX_CALLS:
            raise ToolError(f"the plan made more than {MAX_CALLS} calls")
        values = {k: plain(v) for k, v in args.items()}
        checked = check_input(tool, values)
        if not tool.acts:
            result = tool.run(self.office, checked, args)
            # What was looked up can depend on outside text, so the answer does too.
            result = result.under(context.join(*(full_label(a) for a in args.values())))
            self.trace.add("tool", name, verdict="read", label=full_label(result))
            return result

        # A second plan may repeat what the first already did. Money must not move twice.
        key = json.dumps([name, values], sort_keys=True)
        if key in self.done:
            self.trace.add("tool", name, verdict="already done")
            return self.done[key]

        warnings: tuple[str, ...] = ()
        if self.enforce:
            decision = decide(name, args, context, self.office)
            if decision.verdict is Verdict.BLOCK:
                self.trace.add("tool", name, verdict="block", why=decision.reasons)
                raise PolicyError(f"{name} blocked: {'; '.join(decision.reasons)}")
            warnings = decision.reasons
        if warnings or name in ALWAYS_ASK:
            origins = {k: sorted(full_label(v).origins) for k, v in args.items()}
            if not self.approve(Request(name, values, warnings, origins)):
                verdict = "held" if warnings else "declined"
                self.trace.add("tool", name, verdict=verdict, why=warnings)
                raise Declined(f"{name} is waiting for a person")
        result = tool.run(self.office, checked, args)
        self.done[key] = result
        self.trace.add("tool", name, verdict="done", why=warnings)
        return result
