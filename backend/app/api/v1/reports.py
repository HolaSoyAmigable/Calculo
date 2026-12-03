"""Endpoints REST para generación y descarga de reportes técnicos PDF y Excel (RF-10)."""

from __future__ import annotations

import uuid
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, Request, status
from fastapi.responses import FileResponse
from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.rbac import ROLE_PRODUCTOR, assert_can_view_parcel, get_current_user
from app.db.models import Parcel, Report, Simulation, User
from app.db.session import get_db
from app.schemas.report import ReportExportRequest, ReportOut
from app.services.audit import log_audit
from app.services.report_service import create_and_store_report

router = APIRouter(prefix="/reports", tags=["Reportes Técnicos"])
settings = get_settings()


def _serialize_report(rep: Report) -> ReportOut:
    prefix = settings.api_v1_prefix
    return ReportOut(
        id=rep.id,
        parcel_id=rep.parcel_id,
        parcel_name=rep.parcel.name if rep.parcel else None,
        simulation_id=rep.simulation_id,
        report_type=rep.report_type,
        file_format=rep.file_format,
        file_name=rep.file_name,
        engine_version=rep.engine_version,
        download_url=f"{prefix}/reports/{rep.id}/download",
        created_at=rep.created_at,
    )


@router.post("/export", response_model=ReportOut, status_code=status.HTTP_201_CREATED)
def export_report(
    request: Request,
    payload: ReportExportRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ReportOut:
    parcel = db.get(Parcel, payload.parcel_id)
    if parcel is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Parcela no encontrada.")
    assert_can_view_parcel(current_user, parcel)

    sim: Simulation | None = None
    if payload.simulation_id is not None:
        sim = db.get(Simulation, payload.simulation_id)
        if sim is None or sim.parcel_id != parcel.id:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Simulación no encontrada o no corresponde a la parcela.",
            )

    try:
        report = create_and_store_report(
            db,
            parcel=parcel,
            sim=sim,
            user_id=current_user.id,
            report_type=payload.report_type,
            file_format=payload.file_format,
        )
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)
        ) from exc

    log_audit(
        db,
        action="reports.export",
        resource_type="report",
        resource_id=str(report.id),
        user_id=current_user.id,
        request=request,
        metadata={"format": payload.file_format, "type": payload.report_type},
    )
    db.commit()
    db.refresh(report)
    return _serialize_report(report)


@router.get("", response_model=list[ReportOut])
def list_reports(
    parcel_id: uuid.UUID | None = None,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[ReportOut]:
    stmt = select(Report).order_by(desc(Report.created_at))
    if parcel_id is not None:
        parcel = db.get(Parcel, parcel_id)
        if parcel is not None:
            assert_can_view_parcel(current_user, parcel)
        stmt = stmt.where(Report.parcel_id == parcel_id)
    elif current_user.role.name == ROLE_PRODUCTOR:
        stmt = stmt.join(Parcel).where(Parcel.owner_id == current_user.id)

    reports = db.scalars(stmt.limit(100)).all()
    return [_serialize_report(r) for r in reports]


@router.get("/{report_id}/download")
def download_report(
    report_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> FileResponse:
    report = db.get(Report, report_id)
    if report is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Reporte no encontrado.")
    assert_can_view_parcel(current_user, report.parcel)

    path = Path(report.file_path)
    if not path.exists():
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Archivo de reporte no disponible."
        )
    media = (
        "application/pdf"
        if report.file_format == "pdf"
        else "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    )
    return FileResponse(path, media_type=media, filename=report.file_name)
