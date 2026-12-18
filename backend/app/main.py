"""AEGIS FastAPI Application Entrypoint."""

from __future__ import annotations

from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.api.auth import router as auth_router
from app.api.health import router as health_router
from app.api.platform import (
    agents_router,
    dashboard_router,
    enterprise_router,
    eval_router,
    knowledge_router,
)
from app.api.workflows import router as workflows_router
from app.core.config import get_settings
from app.core.exceptions import AegisError
from app.core.logging import configure_logging, get_logger
from app.core.rate_limit import RateLimitMiddleware
from app.database.seed import seed_database
from app.database.session import SessionLocal, init_db

settings = get_settings()
configure_logging(settings.log_level)
logger = get_logger(__name__)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    logger.info(
        "Starting AEGIS API (mode=%s, effective_llm=%s, db_dialect=%s)",
        settings.aegis_mode,
        settings.effective_llm_provider,
        "sqlite" if settings.is_sqlite else "postgresql",
    )
    init_db()
    with SessionLocal() as db:
        seed_info = seed_database(db)
        logger.info("Seed check complete: %s", seed_info)
    yield
    logger.info("AEGIS API shutdown complete.")


def create_app() -> FastAPI:
    app = FastAPI(
        title="AEGIS – Autonomous Enterprise Intelligence & Operations System",
        version=settings.app_version,
        description=(
            "Open-source autonomous enterprise operations platform powered by locally hosted "
            "open-weight LLMs (Ollama/Qwen2.5-7B-Instruct default) and stateful LangGraph orchestration."
        ),
        lifespan=lifespan,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    app.add_middleware(RateLimitMiddleware, requests_per_minute=settings.rate_limit_per_minute)

    @app.exception_handler(AegisError)
    async def aegis_error_handler(_request: Request, exc: AegisError):
        return JSONResponse(
            status_code=exc.status_code,
            content={"detail": exc.message, "code": exc.code},
        )

    @app.exception_handler(Exception)
    async def unhandled_exception_handler(_request: Request, exc: Exception):
        logger.exception("Unhandled server exception: %s", exc)
        return JSONResponse(
            status_code=500,
            content={"detail": "An unexpected internal error occurred.", "code": "internal_error"},
        )

    prefix = settings.api_v1_prefix
    app.include_router(health_router, prefix=prefix)
    app.include_router(auth_router, prefix=prefix)
    app.include_router(dashboard_router, prefix=prefix)
    app.include_router(workflows_router, prefix=prefix)
    app.include_router(agents_router, prefix=prefix)
    app.include_router(approvals_router, prefix=prefix)
    app.include_router(knowledge_router, prefix=prefix)
    app.include_router(enterprise_router, prefix=prefix)
    app.include_router(eval_router, prefix=prefix)

    @app.get("/")
    def root():
        return {
            "name": settings.app_name,
            "version": settings.app_version,
            "mode": settings.aegis_mode,
            "docs": "/docs",
            "health": f"{prefix}/health",
        }

    return app


from app.api.approvals import router as approvals_router  # noqa: E402

app = create_app()
