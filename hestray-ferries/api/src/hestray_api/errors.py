"""Problems a caller can act on. Each has an HTTP status and a code that never changes."""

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


class Invalid(AppError):
    status = 422
    code = "invalid"


class Closed(AppError):
    status = 409
    code = "closed"


class NoRoom(AppError):
    status = 409
    code = "no_room"


class KeyReused(AppError):
    status = 409
    code = "key_reused"
