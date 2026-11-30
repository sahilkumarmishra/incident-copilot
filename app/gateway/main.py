"""
Gateway service - the "reception desk".

Customers talk only to the gateway. It passes their order to the orders
service, along with the same token number (X-Request-ID).
"""
import os
from contextlib import asynccontextmanager

import httpx
from fastapi import FastAPI
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from common.observability import JsonLogger, install_request_logging, request_id_var

SERVICE_NAME = "gateway"
ORDERS_URL = os.getenv("ORDERS_URL", "http://orders:8000")

log = JsonLogger(SERVICE_NAME)
http = None  # one shared HTTP client, created when the app starts


@asynccontextmanager
async def lifespan(app: FastAPI):
    global http
    http = httpx.AsyncClient(timeout=5.0)   # give up on other services after 5 seconds
    log.info("gateway started", orders_url=ORDERS_URL)
    yield
    await http.aclose()


app = FastAPI(title="Gateway", lifespan=lifespan)
install_request_logging(app, log)


class OrderIn(BaseModel):
    customer: str
    item: str
    quantity: int = Field(ge=1, le=20)


@app.get("/health")
async def health():
    """Shallow check: 'is this program running?'"""
    return {"status": "ok", "service": SERVICE_NAME}


@app.post("/orders")
async def place_order(order: OrderIn):
    """Customer places an order -> forward it to the orders service."""
    try:
        resp = await http.post(
            f"{ORDERS_URL}/orders",
            json=order.model_dump(),
            headers={"X-Request-ID": request_id_var.get()},   # pass the token along
        )
    except httpx.HTTPError as exc:
        log.error("could not reach orders service",
                  error=type(exc).__name__, detail=str(exc)[:300])
        return JSONResponse(status_code=502, content={"error": "orders service unreachable"})

    if resp.status_code >= 400:
        log.warning("orders service returned an error", upstream_status=resp.status_code)
    try:
        body = resp.json()
    except ValueError:
        body = {"error": resp.text[:200]}
    return JSONResponse(status_code=resp.status_code, content=body)
