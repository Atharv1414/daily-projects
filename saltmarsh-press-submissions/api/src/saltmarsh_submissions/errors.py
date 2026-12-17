"""Domain errors. Each carries an HTTP status and a stable machine-readable code."""

from __future__ import annotations


class AppError(Exception):
    status = 400
    code = "bad_request"

    def __init__(self, message: str, details: list[dict] | None = None) -> None:
        super().__init__(message)
        self.message = message
        self.details = details or []


class NotFound(AppError):
    status = 404
    code = "not_found"


class Unauthorised(AppError):
    status = 401
    code = "unauthorised"


class Forbidden(AppError):
    status = 403
    code = "forbidden"


class Conflict(AppError):
    status = 409
    code = "conflict"


class WindowClosed(AppError):
    status = 409
    code = "window_closed"


class WindowFull(AppError):
    status = 409
    code = "window_full"


class LeaseLost(AppError):
    status = 409
    code = "lease_lost"


class InvalidTransition(AppError):
    status = 409
    code = "invalid_transition"
