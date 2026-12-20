"""Errors that callers are expected to handle."""


class ErasureError(Exception):
    """Base class for everything this package raises on purpose."""


class KeyShredded(ErasureError):
    """The subject's key no longer exists, so their data cannot be read by anyone."""


class SubjectNotFound(ErasureError):
    """No live subject has this identifier."""


class NotAllowed(ErasureError):
    """The request is in a state, or under a hold, that forbids this step."""


class VerificationFailed(ErasureError):
    """Something that belongs to an erased person is still in the lake."""


class LakeBusy(ErasureError):
    """Another process is loading or erasing."""
