"""Exceptions with clear meanings for the harness."""


class GateError(Exception):
    """Base class."""


class LLMError(GateError):
    """A model call failed, was refused, or the scripted model ran out of responses."""


class ConfigError(GateError):
    """The gate policy or a prompt file is invalid."""


class RunFileError(GateError):
    """A saved run cannot be read, or two runs cannot be compared (different cases or checks)."""
