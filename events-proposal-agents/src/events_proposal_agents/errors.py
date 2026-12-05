"""Exceptions with clear meanings for the agent loop."""


class AgentError(Exception):
    """Base class."""


class ToolInputError(AgentError):
    """The model called a tool with arguments that fail validation; returned to it as an error."""


class ToolNotAllowed(AgentError):
    """The model tried a tool outside its role's allowlist."""


class BudgetExceeded(AgentError):
    """Step or token budget used up; the run stops and escalates to a person."""


class LLMError(AgentError):
    """The model call failed, refused, or the scripted model ran out of turns."""
