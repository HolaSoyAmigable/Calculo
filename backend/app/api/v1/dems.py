"""Endpoints REST para gestión de DEMs, análisis de terreno y overlays 2D/3D (RF-02)."""

from __future__ import annotations

import shutil
import uuid
from pathlib import Path

from fastapi import APIRouter, Depends, File, Form, HTTPException, Request, UploadFile, status
from fastapi.responses import FileResponse
from hydrology_engine import UNCERTAINTY_NOTE
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.rbac import (
    ROLE_ADMIN,
    ROLE_ANALISTA,
    assert_can_view_parcel,
    get_current_user,
    require_roles,
)
from app.db.models import DEM, Parcel, Simulation, User
from app.db.session import get_db
from app.schemas.dem import (
    DEMInterpolateRequest,
    DEMOut,
    HydrologyNetworkOut,
    HydrologyProcessRequest,
)
from app.services.audit import log_audit
from app.services.dem_service import (
    create_interpolated_dem,
    create_uploaded_dem,
    delete_dem_artifacts,
    get_dem_mesh,
    get_dem_overlay_path,
)
from app.services.hydrology_service import load_dem_hydrology, process_dem_hydrology

router = APIRouter(tags=["Terreno y DEM (3D)"])
settings = get_settings()


def _serialize_dem(dem: DEM) -> DEMOut:
    prefix = settings.api_v1_prefix
    overlays = {
        "elevation": f"{prefix}/dems/{dem.id}/overlay/elevation.png",
        "slope_deg": f"{prefix}/dems/{dem.id}/overlay/slope_deg.png",
        "slope_pct": f"{prefix}/dems/{dem.id}/overlay/slope_pct.png",
        "depressions": f"{prefix}/dems/{dem.id}/overlay/depressions.png",
    }
    if dem.hydrology_stats:
        overlays["flow_dir"] = f"{prefix}/dems/{dem.id}/overlay/flow_dir.png"
        overlays["flow_acc"] = f"{prefix}/dems/{dem.id}/overlay/flow_acc.png"
    return DEMOut(
        id=dem.id,
        parcel_id=dem.parcel_id,
        name=dem.name,
        source_type=dem.source_type,
        interpolation_method=dem.interpolation_method,
        resolution_m=dem.resolution_m,
        crs_epsg=dem.crs_epsg,
        bbox_wgs84=dem.bbox_wgs84,
        stats_json=dem.stats_json,
        hydrology_stats=dem.hydrology_stats,
        data_origin=dem.data_origin,
        engine_version=dem.engine_version,
        uncertainty_note=UNCERTAINTY_NOTE,
        overlay_urls=overlays,
        created_at=dem.created_at,
    )


def _get_parcel_or_404(db: Session, parcel_id: uuid.UUID) -> Parcel:
    parcel = db.get(Parcel, parcel_id)
    if parcel is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Parcela no encontrada.")
    return parcel


def _get_dem_or_404(db: Session, dem_id: uuid.UUID) -> DEM:
    dem = db.get(DEM, dem_id)
    if dem is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="DEM no encontrado.")
    return dem


@router.get("/parcels/{parcel_id}/dems", response_model=list[DEMOut])
def list_parcel_dems(
    parcel_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[DEMOut]:
    parcel = _get_parcel_or_404(db, parcel_id)
    assert_can_view_parcel(current_user, parcel)
    dems = db.scalars(
        select(DEM).where(DEM.parcel_id == parcel_id).order_by(DEM.created_at.desc())
    ).all()
    return [_serialize_dem(d) for d in dems]


@router.post(
    "/parcels/{parcel_id}/dems/interpolate",
    response_model=DEMOut,
    status_code=status.HTTP_201_CREATED,
)
def interpolate_parcel_dem(
    parcel_id: uuid.UUID,
    request: Request,
    payload: DEMInterpolateRequest,
    current_user: User = Depends(require_roles(ROLE_ADMIN, ROLE_ANALISTA)),
    db: Session = Depends(get_db),
) -> DEMOut:
    parcel = _get_parcel_or_404(db, parcel_id)
    try:
        dem = create_interpolated_dem(
            db,
            parcel=parcel,
            method=payload.method,
            resolution_m=payload.resolution_m,
            idw_power=payload.idw_power,
            name=payload.name,
        )
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=str(exc),
        ) from exc

    log_audit(
        db,
        action="dems.interpolate",
        resource_type="dem",
        resource_id=str(dem.id),
        user_id=current_user.id,
        request=request,
        metadata={
            "parcel_id": str(parcel_id),
            "method": payload.method,
            "resolution_m": dem.resolution_m,
        },
    )
    db.commit()
    db.refresh(dem)
    return _serialize_dem(dem)


@router.post(
    "/parcels/{parcel_id}/dems/upload",
    response_model=DEMOut,
    status_code=status.HTTP_201_CREATED,
)
async def upload_parcel_dem(
    parcel_id: uuid.UUID,
    request: Request,
    file: UploadFile = File(...),
    name: str | None = Form(default=None),
    data_origin: str = Form(default="measured"),
    current_user: User = Depends(require_roles(ROLE_ADMIN, ROLE_ANALISTA)),
    db: Session = Depends(get_db),
) -> DEMOut:
    parcel = _get_parcel_or_404(db, parcel_id)
    content = await file.read()
    if len(content) > settings.max_upload_bytes:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail=(
                f"El GeoTIFF excede el tamaño máximo permitido ({settings.max_upload_size_mb} MB)."
            ),
        )
    if data_origin not in {"measured", "synthetic_demo", "estimated"}:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="data_origin inválido.",
        )

    try:
        dem = create_uploaded_dem(
            db,
            parcel=parcel,
            file_bytes=content,
            filename=file.filename or "dem.tif",
            name=name,
            data_origin=data_origin,
        )
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"No se pudo procesar el GeoTIFF: {exc}",
        ) from exc

    log_audit(
        db,
        action="dems.upload",
        resource_type="dem",
        resource_id=str(dem.id),
        user_id=current_user.id,
        request=request,
        metadata={"parcel_id": str(parcel_id), "filename": file.filename},
    )
    db.commit()
    db.refresh(dem)
    return _serialize_dem(dem)


@router.get("/dems/{dem_id}", response_model=DEMOut)
def get_dem_detail(
    dem_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> DEMOut:
    dem = _get_dem_or_404(db, dem_id)
    assert_can_view_parcel(current_user, dem.parcel)
    return _serialize_dem(dem)


@router.get("/dems/{dem_id}/mesh")
def get_dem_mesh_endpoint(
    dem_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, object]:
    dem = _get_dem_or_404(db, dem_id)
    assert_can_view_parcel(current_user, dem.parcel)
    try:
        mesh = get_dem_mesh(dem)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    mesh["dem_id"] = str(dem.id)
    mesh["dem_name"] = dem.name
    mesh["data_origin"] = dem.data_origin
    mesh["engine_version"] = dem.engine_version
    mesh["uncertainty_note"] = UNCERTAINTY_NOTE
    return mesh


@router.get("/dems/{dem_id}/overlay/{layer}.png")
def get_dem_overlay_png(
    dem_id: uuid.UUID,
    layer: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> FileResponse:
    dem = _get_dem_or_404(db, dem_id)
    assert_can_view_parcel(current_user, dem.parcel)
    try:
        path = get_dem_overlay_path(dem, layer)
    except (ValueError, FileNotFoundError) as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    return FileResponse(path, media_type="image/png")


@router.post("/dems/{dem_id}/hydrology/process", response_model=HydrologyNetworkOut)
def process_hydrology_endpoint(
    dem_id: uuid.UUID,
    request: Request,
    payload: HydrologyProcessRequest,
    current_user: User = Depends(require_roles(ROLE_ADMIN, ROLE_ANALISTA)),
    db: Session = Depends(get_db),
) -> HydrologyNetworkOut:
    dem = _get_dem_or_404(db, dem_id)
    try:
        result = process_dem_hydrology(
            db,
            dem=dem,
            preserve_depressions=payload.preserve_depressions,
            min_real_depression_depth_m=payload.min_real_depression_depth_m,
            stream_threshold_cells=payload.stream_threshold_cells,
        )
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)
        ) from exc

    log_audit(
        db,
        action="dems.hydrology_process",
        resource_type="dem",
        resource_id=str(dem.id),
        user_id=current_user.id,
        request=request,
        metadata={
            "preserve_depressions": payload.preserve_depressions,
            "stream_threshold_cells": result["stats"]["stream_threshold_cells"],
        },
    )
    db.commit()
    return HydrologyNetworkOut.model_validate(result)


@router.get("/dems/{dem_id}/hydrology", response_model=HydrologyNetworkOut)
def get_hydrology_endpoint(
    dem_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> HydrologyNetworkOut:
    dem = _get_dem_or_404(db, dem_id)
    assert_can_view_parcel(current_user, dem.parcel)
    try:
        data = load_dem_hydrology(dem)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    return HydrologyNetworkOut.model_validate(data)


@router.delete("/dems/{dem_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_dem(
    dem_id: uuid.UUID,
    request: Request,
    current_user: User = Depends(require_roles(ROLE_ADMIN, ROLE_ANALISTA)),
    db: Session = Depends(get_db),
) -> None:
    dem = _get_dem_or_404(db, dem_id)
    sim_dirs = [
        Path(settings.storage_dir) / "simulations" / str(sim_id)
        for sim_id in db.scalars(select(Simulation.id).where(Simulation.dem_id == dem_id)).all()
    ]
    db.delete(dem)
    log_audit(
        db,
        action="dems.delete",
        resource_type="dem",
        resource_id=str(dem_id),
        user_id=current_user.id,
        request=request,
    )
    db.commit()
    delete_dem_artifacts(dem)
    for folder in sim_dirs:
        if folder.exists():
            shutil.rmtree(folder, ignore_errors=True)
