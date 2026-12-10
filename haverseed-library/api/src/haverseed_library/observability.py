"""JSON logs with a request id, so one request can be followed through the log."""

from __future__ import annotations

import contextvars
import json
import logging
import time
import uuid

from fastapi import FastAPI, Request

request_id: contextvars.ContextVar[str] = contextvars.ContextVar("request_id", default="-")
_STANDARD = set(vars(logging.makeLogRecord({}))) | {"message", "asctime"}


class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        entry = {
            "at": self.formatTime(record, "%Y-%m-%dT%H:%M:%S"),
            "level": record.levelname,
            "event": record.getMessage(),
            "request_id": request_id.get(),
        }
        entry |= {k: v for k, v in vars(record).items() if k not in _STANDARD}
        if record.exc_info:
            entry["error"] = self.formatException(record.exc_info)
        return json.dumps(entry, default=str)


def configure_logging(level: str) -> None:
    handler = logging.StreamHandler()
    handler.setFormatter(JsonFormatter())
    logger = logging.getLogger("haverseed_library")
    logger.handlers = [handler]
    logger.setLevel(level)
    logger.propagate = False


def add_request_logging(app: FastAPI) -> None:
    log = logging.getLogger("haverseed_library.http")

    @app.middleware("http")
    async def record(request: Request, call_next):
        token = request_id.set(uuid.uuid4().hex[:12])
        started = time.perf_counter()
        try:
            response = await call_next(request)
            response.headers["X-Request-Id"] = request_id.get()
            log.info(
                "request",
                extra={
                    "method": request.method,
                    "path": request.url.path,  # never the headers: they carry the card number
                    "status": response.status_code,
                    "ms": round((time.perf_counter() - started) * 1000, 1),
                },
            )
            return response
        finally:
            request_id.reset(token)
