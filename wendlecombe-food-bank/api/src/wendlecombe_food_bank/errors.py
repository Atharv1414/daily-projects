"""Domain errors and their HTTP mapping. Every error body has the same shape:
{"error": {"code": ..., "message": ..., "details": [...]?}}."""

from __future__ import annotations

from typing import Any

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse


class FoodBankError(Exception):
    status = 400
    code = "bad_request"

    def __init__(self, message: str, details: list[Any] | None = None) -> None:
        super().__init__(message)
        self.details = details or []


class NotFound(FoodBankError):
    status = 404
    code = "not_found"


class Unauthorised(FoodBankError):
    status = 401
    code = "unauthorised"


class Forbidden(FoodBankError):
    status = 403
    code = "forbidden"


class Conflict(FoodBankError):
    status = 409
    code = "conflict"


class NeedsReview(FoodBankError):
    """The household has used its allowance of parcels; a coordinator must approve."""

    status = 409
    code = "needs_review"


class InvalidState(FoodBankError):
    status = 409
    code = "invalid_state"


def body(code: str, message: str, details: list[Any] | None = None) -> dict[str, Any]:
    out: dict[str, Any] = {"error": {"code": code, "message": message}}
    if details:
        out["error"]["details"] = details
    return out


def install(app: FastAPI) -> None:
    @app.exception_handler(FoodBankError)
    async def domain_error(_: Request, exc: FoodBankError) -> JSONResponse:
        headers = {"WWW-Authenticate": "Bearer"} if isinstance(exc, Unauthorised) else None
        return JSONResponse(
            body(exc.code, str(exc), exc.details), status_code=exc.status, headers=headers
        )

    @app.exception_handler(RequestValidationError)
    async def validation_error(_: Request, exc: RequestValidationError) -> JSONResponse:
        details = [
            {"loc": [str(p) for p in e.get("loc", ())], "message": e.get("msg", "")}
            for e in exc.errors()
        ]
        return JSONResponse(
            body("invalid", "the request did not pass validation", details), status_code=422
        )
