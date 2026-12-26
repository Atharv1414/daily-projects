"""Errors a visitor can do something about. Each has a stable code and a sentence to show."""

from __future__ import annotations


class ClinicError(Exception):
    status = 400
    code = "bad_request"

    def __init__(self, message: str) -> None:
        super().__init__(message)
        self.message = message

    def as_dict(self) -> dict:
        return {"error": {"code": self.code, "message": self.message, "details": []}}


class NotFound(ClinicError):
    status = 404
    code = "not_found"


class SlotTaken(ClinicError):
    status = 409
    code = "slot_taken"


class HoldExpired(ClinicError):
    status = 410
    code = "hold_expired"


class NotOffered(ClinicError):
    status = 422
    code = "not_offered"
