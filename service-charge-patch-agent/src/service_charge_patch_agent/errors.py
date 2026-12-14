"""Exceptions the harness raises. Tool errors go back to the model; the others stop a run."""


class HarnessError(Exception):
    """Base class."""


class ToolError(HarnessError):
    """A tool call failed for a reason the model can act on (bad input, no match, tests failing)."""


class PolicyViolation(ToolError):
    """A tool call broke a rule enforced in code (sandbox escape, test edit, banned construct)."""

    def __init__(self, rule: str, message: str) -> None:
        super().__init__(f"{rule}: {message}")
        self.rule = rule


class LLMError(HarnessError):
    """The model call failed or was refused."""
