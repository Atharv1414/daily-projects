"""Domain errors. Each carries an HTTP status and a stable machine-readable code."""

from __future__ import annotations


class AppError(Exception):
    status = 400
    code = "bad_request"

    def __init__(self, message: str) -> None:
        super().__init__(message)
        self.message = message


class NotFound(AppError):
    status = 404
    code = "not_found"


class Conflict(AppError):
    status = 409
    code = "conflict"


class AlreadyPledged(Conflict):
    code = "already_pledged"


class IdempotencyMismatch(Conflict):
    code = "idempotency_mismatch"


class InvalidRequest(AppError):
    status = 422
    code = "invalid"


class Unauthorised(AppError):
    status = 401
    code = "unauthorised"


class TooManyRequests(AppError):
    status = 429
    code = "rate_limited"
