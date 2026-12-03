"""Endpoint de estado del servicio y versión del motor hidrológico."""

from __future__ import annotations

from fastapi import APIRouter
from hydrology_engine import ENGINE_DISPLAY_NAME
from hydrology_engine import __version__ as ENGINE_VERSION

router = APIRouter(tags=["Salud"])


@router.get("/health")
def health_check() -> dict[str, str]:
    return {
        "status": "ok",
        "engine_version": ENGINE_VERSION,
        "engine_display_name": ENGINE_DISPLAY_NAME,
    }
