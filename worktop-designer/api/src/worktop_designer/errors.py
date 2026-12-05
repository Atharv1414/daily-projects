"""Domain errors, each mapped to one HTTP status and a stable error code."""

from __future__ import annotations

from typing import Any


class AppError(Exception):
    status = 400
    code = "bad_request"

    def __init__(self, message: str, details: Any = None) -> None:
        super().__init__(message)
        self.message = message
        self.details = details

    def as_dict(self) -> dict[str, Any]:
        body: dict[str, Any] = {"code": self.code, "message": self.message}
        if self.details is not None:
            body["details"] = self.details
        return {"error": body}


class DesignInvalid(AppError):
    status = 422
    code = "design_invalid"

    def __init__(self, problems: list) -> None:
        super().__init__(
            "The workshop cannot make this design as drawn",
            [p.as_dict() for p in problems],
        )
        self.problems = problems


class NotFound(AppError):
    status = 404
    code = "not_found"


class StaleRevision(AppError):
    status = 409
    code = "stale_revision"


class QuoteLocked(AppError):
    status = 409
    code = "quote_locked"


class WeekFull(AppError):
    status = 409
    code = "week_full"


class WeekNotOffered(AppError):
    status = 409
    code = "week_not_offered"


class IdempotencyConflict(AppError):
    status = 409
    code = "idempotency_conflict"
