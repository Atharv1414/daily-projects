"""Errors a caller can act on."""


class LiveViewsError(Exception):
    """Base class for everything this package raises on purpose."""


class PlanError(LiveViewsError):
    """A view definition does not make sense."""


class InvalidEventError(LiveViewsError):
    """An event cannot be understood. It is set aside, and the stream goes on."""


class StateError(LiveViewsError):
    """Stored state does not fit the code or the log. Going on would give wrong figures."""
