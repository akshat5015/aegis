"""Service health checks with graceful degradation reporting."""

from __future__ import annotations

from typing import Any

from sqlalchemy import text

from app.core.config import get_settings
from app.database.session import engine
from app.providers.factory import build_llm_provider, get_embedding_provider


async def check_all_services() -> dict[str, Any]:
    settings = get_settings()

    # Database
    db_status: dict[str, Any] = {"dialect": engine.dialect.name}
    try:
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
        db_status["status"] = "ok"
        if engine.dialect.name == "postgresql":
            with engine.connect() as conn:
                res = conn.execute(
                    text("SELECT extname FROM pg_extension WHERE extname = 'vector'")
                ).fetchone()
                db_status["pgvector"] = bool(res)
    except Exception as exc:
        db_status["status"] = "unavailable"
        db_status["error"] = str(exc)

    # Redis
    redis_status: dict[str, Any] = {"enabled": settings.redis_enabled}
    if not settings.redis_enabled:
        redis_status["status"] = "disabled"
    else:
        try:
            import redis

            client = redis.from_url(settings.redis_url, socket_connect_timeout=1.5)
            client.ping()
            redis_status["status"] = "ok"
            client.close()
        except Exception as exc:
            redis_status["status"] = "unavailable"
            redis_status["error"] = str(exc)
            redis_status["note"] = "In-memory event broker active as local fallback."

    # LLM provider
    llm_provider = build_llm_provider(settings)
    llm_status = await llm_provider.health_check()

    # Embeddings
    embed_status = get_embedding_provider().health_check()

    overall = "ok" if db_status.get("status") == "ok" else "degraded"
    return {
        "status": overall,
        "app": settings.app_name,
        "version": settings.app_version,
        "mode": settings.aegis_mode,
        "effective_llm_provider": settings.effective_llm_provider,
        "database": db_status,
        "redis": redis_status,
        "llm": llm_status,
        "embeddings": embed_status,
    }
