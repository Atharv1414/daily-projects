"""Domain errors, each carrying an HTTP status and a machine-readable code."""

from __future__ import annotations


class DomainError(Exception):
    status_code = 400
    code = "bad_request"

    def __init__(self, message: str, *, code: str | None = None) -> None:
        super().__init__(message)
        self.message = message
        if code is not None:
            self.code = code


class NotAuthenticated(DomainError):
    status_code = 401
    code = "not_authenticated"


class Forbidden(DomainError):
    status_code = 403
    code = "forbidden"


class NotFound(DomainError):
    status_code = 404
    code = "not_found"


class Conflict(DomainError):
    status_code = 409
    code = "conflict"


class PreconditionFailed(DomainError):
    """The client's ``If-Match`` version is stale: someone else changed the ticket first."""

    status_code = 412
    code = "version_mismatch"


class PreconditionRequired(DomainError):
    status_code = 428
    code = "if_match_required"
