"""Health, runtime mode, and provider status endpoints."""

from __future__ import annotations

from fastapi import APIRouter

from app.database.health import check_all_services

router = APIRouter(tags=["Health & System"])


@router.get("/health")
async def health():
    return await check_all_services()
