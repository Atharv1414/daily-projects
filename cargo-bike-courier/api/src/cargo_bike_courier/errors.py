"""Domain errors. Each carries the HTTP status and a stable machine-readable code."""

from __future__ import annotations


class CourierError(Exception):
    status = 400
    code = "bad_request"

    def __init__(self, message: str) -> None:
        super().__init__(message)
        self.message = message


class UnknownPlace(CourierError):
    status = 422
    code = "unknown_place"

    def __init__(self, place: str) -> None:
        super().__init__(f"unknown place '{place}'")


class NoRoute(CourierError):
    status = 422
    code = "no_route"


class InvalidParcel(CourierError):
    status = 422
    code = "invalid_parcel"


class SlotUnavailable(CourierError):
    status = 409
    code = "slot_unavailable"


class NotFound(CourierError):
    status = 404
    code = "not_found"


class Conflict(CourierError):
    status = 409
    code = "conflict"


class IdempotencyMismatch(CourierError):
    status = 422
    code = "idempotency_key_reused"


class Unauthorised(CourierError):
    status = 401
    code = "unauthorised"


class Forbidden(CourierError):
    status = 403
    code = "forbidden"
