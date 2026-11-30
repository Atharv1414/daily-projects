class AuditError(Exception):
    """Base class for expected failures."""


class ConfigError(AuditError):
    pass


class LLMError(AuditError):
    pass


class ToolInputError(AuditError):
    """A tool was called with arguments that fail validation; the model is told why."""


class NotFoundError(AuditError):
    pass


class PolicyViolation(AuditError):
    """A side-effecting action breaks a hard rule, whatever the model decided."""
