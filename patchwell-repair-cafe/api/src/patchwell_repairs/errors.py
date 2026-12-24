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


class SlotTaken(AppError):
    """Somebody else has the last bench that could take this. `details` lists other times."""

    status = 409
    code = "slot_taken"


class NotAllowedNow(AppError):
    status = 409
    code = "not_allowed_now"
