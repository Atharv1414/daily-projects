"""Every way a run can stop on purpose."""


class DeskError(Exception):
    """Base class. The message is always safe to show to the planner: it never quotes an email."""


class PlanError(DeskError):
    """The plan uses something the language does not have, or runs past a limit."""


class ToolError(DeskError):
    """A tool was called wrongly or could not do what was asked."""


class PolicyError(DeskError):
    """A value from the wrong place was about to reach a sensitive argument."""


class Declined(DeskError):
    """A person looked at the action and said no."""


class Mismatch(DeskError):
    """`confirm` found that an outside figure disagrees with the firm's own."""


class LLMError(DeskError):
    """The model could not be reached, declined, or did not return what was asked for."""
