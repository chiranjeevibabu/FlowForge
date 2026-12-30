from __future__ import annotations

import logging
from contextlib import asynccontextmanager
from typing import AsyncGenerator

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy import text

from app.api import auth, credentials, dashboard, executions, webhooks, workflows, ws
from app.core.config import get_settings
from app.core.database import engine
from app.services.scheduler import scheduler

logger = logging.getLogger(__name__)
settings = get_settings()


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncGenerator[None, None]:
    scheduler.start()
    yield
    await scheduler.stop()


app = FastAPI(
    title="FlowForge API",
    description="Visual workflow automation SaaS backend powered by FastAPI, SQLAlchemy 2.x, and WebSockets.",
    version="1.0.0",
    lifespan=lifespan,
    docs_url="/api/docs",
    openapi_url="/api/openapi.json",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list or ["http://localhost:5173"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.exception_handler(Exception)
async def unhandled_exception_handler(_: Request, exc: Exception) -> JSONResponse:
    logger.exception("Unhandled error: %s", exc)
    return JSONResponse(
        status_code=500,
        content={"detail": "An internal server error occurred."},
    )


@app.get(f"{settings.api_v1_prefix}/health", tags=["System"])
def health_check() -> dict[str, object]:
    db_status = "ok"
    try:
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
    except Exception:
        db_status = "unavailable"
    return {
        "status": "ok" if db_status == "ok" else "degraded",
        "service": "flowforge-backend",
        "version": "1.0.0",
        "database": db_status,
        "scheduler_enabled": settings.scheduler_enabled,
    }


prefix = settings.api_v1_prefix
app.include_router(auth.router, prefix=prefix)
app.include_router(workflows.router, prefix=prefix)
app.include_router(executions.router, prefix=prefix)
app.include_router(credentials.router, prefix=prefix)
app.include_router(dashboard.router, prefix=prefix)
app.include_router(webhooks.router, prefix=prefix)
app.include_router(ws.router, prefix=prefix)
