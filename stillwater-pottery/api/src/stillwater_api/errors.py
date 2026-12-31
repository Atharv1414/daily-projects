"""Errors the studio can act on, rather than stack traces."""

from __future__ import annotations


class StillwaterError(Exception):
    """Base class, so one `except` catches everything this service raises."""

    status_code = 400
    code = "error"


class ContractError(StillwaterError):
    """The shared rulebook is missing or malformed: nothing else can be trusted."""

    status_code = 500
    code = "contract_invalid"


class ValidationError(StillwaterError):
    status_code = 422
    code = "validation_failed"


class NotFoundError(StillwaterError):
    status_code = 404
    code = "not_found"


class CapacityError(StillwaterError):
    """The firing filled up, or this member has asked for more than their share."""

    status_code = 409
    code = "no_space"


class ConflictError(StillwaterError):
    """The firing is closed, cancelled, or the booking has already gone."""

    status_code = 409
    code = "conflict"


class AuthError(StillwaterError):
    status_code = 401
    code = "unauthorised"
