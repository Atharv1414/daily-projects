"""What can go wrong, by who should deal with it."""

from __future__ import annotations


class ProbateError(Exception):
    """Base for everything raised on purpose here."""


class ToolRefused(ProbateError):
    """The model asked for something it may not do. It is told why and can try something else."""


class LLMError(ProbateError):
    """The model could not answer. The run stops where it is and can be resumed."""


class LostLease(ProbateError):
    """Another worker has taken this run over. Stop at once: nothing more may be written."""


class BudgetSpent(ProbateError):
    """The run used all the model calls it was allowed."""


class Crash(BaseException):
    """A simulated power cut. Not an Exception, so nothing can catch it by accident."""
