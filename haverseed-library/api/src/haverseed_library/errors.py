"""Errors the API can explain to a person. Each has a stable code for the website."""

from __future__ import annotations


class LibraryError(Exception):
    status = 400
    code = "bad_request"

    def __init__(self, message: str, details: list[str] | None = None) -> None:
        super().__init__(message)
        self.message = message
        self.details = details or []


class NotFound(LibraryError):
    status = 404
    code = "not_found"


class Unauthorised(LibraryError):
    status = 401
    code = "unauthorised"


class Forbidden(LibraryError):
    status = 403
    code = "forbidden"


class OutOfStock(LibraryError):
    status = 409
    code = "out_of_stock"


class AllowanceUsed(LibraryError):
    status = 409
    code = "allowance_used"


class Conflict(LibraryError):
    status = 409
    code = "conflict"
