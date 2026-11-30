"""
Orders service - the "kitchen order book".

Receives orders from the gateway and saves them in the Postgres database.
"""
import asyncio
import os
from contextlib import asynccontextmanager

import psycopg
from fastapi import FastAPI, HTTPException
from fastapi.responses import JSONResponse
from psycopg_pool import AsyncConnectionPool, PoolTimeout
from pydantic import BaseModel, Field

from common.observability import JsonLogger, install_request_logging, request_id_var

SERVICE_NAME = "orders"
DATABASE_URL = os.environ["DATABASE_URL"]
# How many database connections we keep open at once. Kept as a setting
# because one of our future faults will shrink it on purpose.
DB_POOL_SIZE = int(os.getenv("DB_POOL_SIZE", "5"))

log = JsonLogger(SERVICE_NAME)
pool = None  # the connection pool, created when the app starts

CREATE_TABLE = """
CREATE TABLE IF NOT EXISTS orders (
    id          SERIAL PRIMARY KEY,
    customer    TEXT NOT NULL,
    item        TEXT NOT NULL,
    quantity    INT  NOT NULL,
    status      TEXT NOT NULL DEFAULT 'created',
    request_id  TEXT,
    created_at  TIMESTAMPTZ NOT NULL DEFAULT now()
)
"""


@asynccontextmanager
async def lifespan(app: FastAPI):
    global pool
    pool = AsyncConnectionPool(DATABASE_URL, min_size=1, max_size=DB_POOL_SIZE,
                               timeout=3.0, open=False)
    await pool.open(wait=False)

    # Create the table. Retry a few times in case the database is still waking up.
    for attempt in range(1, 11):
        try:
            async with pool.connection() as conn:
                await conn.execute(CREATE_TABLE)
            break
        except (psycopg.OperationalError, PoolTimeout) as exc:
            log.warning("database not ready, retrying", attempt=attempt, error=type(exc).__name__)
            await asyncio.sleep(2)

    log.info("orders service started", pool_size=DB_POOL_SIZE)
    yield
    await pool.close()


app = FastAPI(title="Orders", lifespan=lifespan)
install_request_logging(app, log)


class OrderIn(BaseModel):
    customer: str
    item: str
    quantity: int = Field(ge=1, le=20)


@app.get("/health")
async def health():
    """Deep check: 'am I running AND can I reach my database?'"""
    try:
        async with pool.connection(timeout=2.0) as conn:
            await conn.execute("SELECT 1")
        return {"status": "ok", "service": SERVICE_NAME, "database": "ok"}
    except (psycopg.OperationalError, PoolTimeout) as exc:
        log.warning("health check: database unreachable", error=type(exc).__name__)
        return JSONResponse(status_code=503,
                            content={"status": "unhealthy", "service": SERVICE_NAME, "database": "down"})


@app.post("/orders")
async def create_order(order: OrderIn):
    try:
        async with pool.connection() as conn:
            cur = await conn.execute(
                "INSERT INTO orders (customer, item, quantity, request_id) "
                "VALUES (%s, %s, %s, %s) RETURNING id",
                (order.customer, order.item, order.quantity, request_id_var.get()),
            )
            order_id = (await cur.fetchone())[0]
    except (psycopg.OperationalError, PoolTimeout) as exc:
        log.error("database error while saving order",
                  error=type(exc).__name__, detail=str(exc)[:300])
        raise HTTPException(status_code=503, detail="database unavailable")

    log.info("order created", order_id=order_id, item=order.item, quantity=order.quantity)
    return {"order_id": order_id, "status": "created"}


@app.get("/orders/{order_id}")
async def get_order(order_id: int):
    async with pool.connection() as conn:
        cur = await conn.execute(
            "SELECT id, customer, item, quantity, status FROM orders WHERE id = %s", (order_id,))
        row = await cur.fetchone()
    if row is None:
        raise HTTPException(status_code=404, detail="order not found")
    return dict(zip(["order_id", "customer", "item", "quantity", "status"], row))
