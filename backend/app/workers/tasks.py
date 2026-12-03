"""Tareas asíncronas RQ para procesos largos (interpolación DEM, simulación y reportes)."""

from __future__ import annotations

import uuid
from typing import Any

from redis import Redis
from rq import Queue
from rq.job import Job

from app.core.config import get_settings
from app.db.models import DEM, Parcel
from app.db.session import SessionLocal
from app.schemas.simulation import SimulationCreate
from app.services.risk_service import load_or_evaluate_risk
from app.services.simulation_service import run_hydrological_simulation


def get_hydrology_queue() -> Queue:
    settings = get_settings()
    conn = Redis.from_url(settings.redis_url)
    return Queue("hydrology", connection=conn, is_async=not settings.rq_sync_mode)


def run_simulation_job(payload_dict: dict[str, Any], user_id: str | None) -> dict[str, Any]:
    """Tarea RQ ejecutable en segundo plano por el contenedor worker."""
    payload = SimulationCreate.model_validate(payload_dict)
    uid = uuid.UUID(user_id) if user_id else None
    with SessionLocal() as db:
        parcel = db.get(Parcel, payload.parcel_id)
        dem = db.get(DEM, payload.dem_id)
        if parcel is None or dem is None:
            raise ValueError("Parcela o DEM inexistente para el job de simulación.")
        sim = run_hydrological_simulation(db, parcel=parcel, dem=dem, payload=payload, user_id=uid)
        load_or_evaluate_risk(db, sim)
        db.commit()
        return {"simulation_id": str(sim.id), "validation_number": sim.validation_number}


def get_job_status(job_id: str) -> dict[str, Any]:
    settings = get_settings()
    conn = Redis.from_url(settings.redis_url)
    job = Job.fetch(job_id, connection=conn)
    return {
        "job_id": job.id,
        "status": job.get_status(refresh=True),
        "result": job.result if job.is_finished else None,
        "error": str(job.exc_info) if job.is_failed else None,
    }
