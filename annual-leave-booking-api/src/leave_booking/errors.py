"""Domain errors that map onto HTTP responses with a stable machine-readable code."""

from __future__ import annotations


class DomainError(Exception):
    """A business-rule failure. ``code`` is stable so clients can branch on it."""

    status_code = 422

    def __init__(self, code: str, message: str, **details: object) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.details = details

    def to_dict(self) -> dict[str, object]:
        body: dict[str, object] = {"code": self.code, "message": self.message}
        if self.details:
            body["details"] = self.details
        return body


class NotFound(DomainError):
    status_code = 404


class Forbidden(DomainError):
    status_code = 403


class Conflict(DomainError):
    status_code = 409
