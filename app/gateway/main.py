"""
Gateway service - the "reception desk" of our food-ordering app.

Every request from a customer comes here first. Later, the gateway will
pass orders on to the orders, payments and delivery services.
For now it does two things:
  1. Answers "are you alive?" at /health
  2. Writes one JSON log line for every request, with a request_id
"""
import json
import logging
import time
import uuid

from fastapi import FastAPI, Request

SERVICE_NAME = "gateway"


# ---------- Logging: one JSON line per event ----------
class JsonFormatter(logging.Formatter):
    """Turns each log message into one line of JSON, so a program can read it later."""

    def format(self, record):
        log = {
            "time": time.strftime("%Y-%m-%dT%H:%M:%S", time.gmtime(record.created)),
            "service": SERVICE_NAME,
            "level": record.levelname,
            "message": record.getMessage(),
        }
        # Extra fields (request_id, path, status...) are added if we passed them in
        log.update(getattr(record, "fields", {}))
        return json.dumps(log)


handler = logging.StreamHandler()          # print logs to the screen (Docker collects them)
handler.setFormatter(JsonFormatter())
logger = logging.getLogger(SERVICE_NAME)
logger.addHandler(handler)
logger.setLevel(logging.INFO)


app = FastAPI(title="Gateway")


# ---------- Middleware: runs around EVERY request ----------
@app.middleware("http")
async def add_request_id_and_log(request: Request, call_next):
    # Use the caller's token number if they sent one, otherwise make a new one
    request_id = request.headers.get("X-Request-ID") or uuid.uuid4().hex[:12]
    start = time.time()

    response = await call_next(request)      # let the actual endpoint do its work

    duration_ms = round((time.time() - start) * 1000, 1)
    response.headers["X-Request-ID"] = request_id   # hand the token back to the caller
    logger.info(
        "request handled",
        extra={"fields": {
            "request_id": request_id,
            "method": request.method,
            "path": request.url.path,
            "status": response.status_code,
            "duration_ms": duration_ms,
        }},
    )
    return response


# ---------- Endpoints ----------
@app.get("/health")
def health():
    """Docker and our tools knock here to check the service is alive."""
    return {"status": "ok", "service": SERVICE_NAME}


@app.get("/")
def home():
    return {"message": "Welcome to the food-ordering gateway"}
