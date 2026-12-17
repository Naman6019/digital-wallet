"""FastAPI application entrypoint."""

from __future__ import annotations

from contextlib import asynccontextmanager
import uuid
from fastapi import FastAPI, Request

from app.config import settings
from app.db.migrate import apply_migrations
from app.db.pool import close_pool, init_pool
from app.errors import register_exception_handlers
from app.routers import admin, transfers, users, wallets


@asynccontextmanager
async def lifespan(_: FastAPI):
    apply_migrations(settings.database_url)
    init_pool(settings.database_url)
    try:
        yield
    finally:
        close_pool()


app = FastAPI(title="Digital Wallet Ledger API", version="0.1.0", lifespan=lifespan)
register_exception_handlers(app)


@app.middleware("http")
async def request_id_middleware(request: Request, call_next):
    request.state.request_id = request.headers.get("X-Request-Id") or str(uuid.uuid4())
    response = await call_next(request)
    response.headers["X-Request-Id"] = request.state.request_id
    return response


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


app.include_router(users.router)
app.include_router(wallets.router)
app.include_router(transfers.router)
app.include_router(admin.router)
