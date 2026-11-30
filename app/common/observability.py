"""
Shared logging code used by EVERY service.

Two jobs:
  1. Write every log as one JSON line (easy for our collector to read later).
  2. Give every request a request_id ("token number") and stamp it on every log line.
"""
import contextvars
import json
import logging
import time
import uuid
from datetime import datetime, timezone

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

# Holds the current request's token number. Each request gets its own value.
request_id_var = contextvars.ContextVar("request_id", default="-")


class JsonLogger:
    """Tiny helper: log.info("message", key=value, ...) -> one JSON line."""

    def __init__(self, service: str):
        self.service = service
        self._logger = logging.getLogger(service)
        self._logger.setLevel(logging.INFO)
        if not self._logger.handlers:
            self._logger.addHandler(logging.StreamHandler())
        self._logger.propagate = False

    def _log(self, level: str, message: str, fields: dict):
        line = {
            "time": datetime.now(timezone.utc).isoformat(timespec="milliseconds"),
            "service": self.service,
            "level": level,
            "message": message,
            "request_id": request_id_var.get(),
        }
        line.update(fields)
        self._logger.log(getattr(logging, level), json.dumps(line))

    def info(self, message, **fields):
        self._log("INFO", message, fields)

    def warning(self, message, **fields):
        self._log("WARNING", message, fields)

    def error(self, message, **fields):
        self._log("ERROR", message, fields)


def install_request_logging(app: FastAPI, log: JsonLogger):
    """Wraps every request: sets the token number, times it, logs the result."""

    @app.middleware("http")
    async def request_logging(request: Request, call_next):
        # Reuse the caller's token if it sent one, otherwise create a new one
        request_id = request.headers.get("X-Request-ID") or uuid.uuid4().hex[:12]
        request_id_var.set(request_id)
        start = time.time()

        try:
            response = await call_next(request)
        except Exception as exc:  # a bug or crash inside the endpoint
            log.error("unhandled error", path=request.url.path,
                      error=type(exc).__name__, detail=str(exc)[:300])
            response = JSONResponse(status_code=500, content={"error": "internal error"})

        duration_ms = round((time.time() - start) * 1000, 1)
        response.headers["X-Request-ID"] = request_id
        fields = dict(method=request.method, path=request.url.path,
                      status=response.status_code, duration_ms=duration_ms)
        # Pick the log level from the result: 5xx = ERROR, 4xx = WARNING
        if response.status_code >= 500:
            log.error("request failed", **fields)
        elif response.status_code >= 400:
            log.warning("request rejected", **fields)
        else:
            log.info("request handled", **fields)
        return response
