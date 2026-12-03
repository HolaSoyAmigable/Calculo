"""Endpoints CRUD de parcelas y puntos de elevación con importación geoespacial (RF-01)."""

from __future__ import annotations

import shutil
import uuid
from pathlib import Path

from fastapi import APIRouter, Depends, File, Form, HTTPException, Request, UploadFile, status
from hydrology_engine.crs import (
    CoordinateValidationError,
    compute_polygon_area_utm,
    parse_polygon_geojson,
    validate_coordinate,
)
from shapely.geometry import Point, mapping
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.rbac import (
    ROLE_ADMIN,
    ROLE_PRODUCTOR,
    ROLE_TECNICO,
    assert_can_view_parcel,
    get_current_user,
    require_roles,
)
from app.db.models import DEM, ElevationPoint, Parcel, Report, Simulation, User
from app.db.session import get_db
from app.schemas.parcel import (
    ElevationPointBatchCreate,
    ElevationPointCreate,
    ElevationPointOut,
    ImportSummaryOut,
    ParcelCreate,
    ParcelOut,
    ParcelUpdate,
)
from app.services.audit import log_audit
from app.services.importers import parse_elevation_points_file, parse_polygon_file

router = APIRouter(prefix="/parcels", tags=["Parcelas y Geografía"])
settings = get_settings()


def _serialize_parcel(db: Session, parcel: Parcel) -> ParcelOut:
    points_count = (
        db.scalar(
            select(func.count(ElevationPoint.id)).where(ElevationPoint.parcel_id == parcel.id)
        )
        or 0
    )
    return ParcelOut(
        id=parcel.id,
        name=parcel.name,
        description=parcel.description,
        geom_polygon=parcel.geom_polygon,
        area_m2=parcel.area_m2,
        area_ha=parcel.area_ha,
        utm_epsg=parcel.utm_epsg,
        centroid_lon=parcel.centroid_lon,
        centroid_lat=parcel.centroid_lat,
        owner_id=parcel.owner_id,
        owner_name=parcel.owner.full_name if parcel.owner else None,
        data_origin=parcel.data_origin,
        points_count=int(points_count),
        created_at=parcel.created_at,
        updated_at=parcel.updated_at,
    )


def _get_parcel_or_404(db: Session, parcel_id: uuid.UUID) -> Parcel:
    parcel = db.get(Parcel, parcel_id)
    if parcel is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Parcela no encontrada.")
    return parcel


@router.get("", response_model=list[ParcelOut])
def list_parcels(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[ParcelOut]:
    stmt = select(Parcel).order_by(Parcel.created_at.desc())
    if current_user.role.name == ROLE_PRODUCTOR:
        stmt = stmt.where(Parcel.owner_id == current_user.id)
    parcels = db.scalars(stmt).all()
    return [_serialize_parcel(db, p) for p in parcels]


@router.post("", response_model=ParcelOut, status_code=status.HTTP_201_CREATED)
def create_parcel(
    request: Request,
    payload: ParcelCreate,
    current_user: User = Depends(require_roles(ROLE_ADMIN, ROLE_TECNICO)),
    db: Session = Depends(get_db),
) -> ParcelOut:
    try:
        poly = parse_polygon_geojson(payload.geometry)
        area_info = compute_polygon_area_utm(poly)
    except CoordinateValidationError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=str(exc),
        ) from exc

    owner_id = payload.owner_id if payload.owner_id is not None else current_user.id
    if payload.owner_id is not None and db.get(User, payload.owner_id) is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="El usuario propietario especificado no existe.",
        )
    parcel = Parcel(
        name=payload.name.strip(),
        description=payload.description.strip() if payload.description else None,
        geom_polygon=dict(mapping(poly)),
        area_m2=area_info.area_m2,
        area_ha=area_info.area_ha,
        utm_epsg=area_info.utm_epsg,
        centroid_lon=area_info.centroid_lon,
        centroid_lat=area_info.centroid_lat,
        owner_id=owner_id,
        data_origin=payload.data_origin,
    )
    db.add(parcel)
    db.flush()
    log_audit(
        db,
        action="parcels.create",
        resource_type="parcel",
        resource_id=str(parcel.id),
        user_id=current_user.id,
        request=request,
        metadata={"name": parcel.name, "area_ha": parcel.area_ha, "utm_epsg": parcel.utm_epsg},
    )
    db.commit()
    db.refresh(parcel)
    return _serialize_parcel(db, parcel)


@router.post("/import-polygon", response_model=ParcelOut, status_code=status.HTTP_201_CREATED)
async def import_parcel_polygon(
    request: Request,
    file: UploadFile = File(...),
    name: str | None = Form(default=None),
    description: str | None = Form(default=None),
    data_origin: str = Form(default="measured"),
    current_user: User = Depends(require_roles(ROLE_ADMIN, ROLE_TECNICO)),
    db: Session = Depends(get_db),
) -> ParcelOut:
    content = await file.read()
    if len(content) > settings.max_upload_bytes:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail=f"El archivo excede el límite de {settings.max_upload_size_mb} MB.",
        )
    if data_origin not in {"measured", "synthetic_demo", "estimated"}:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="data_origin inválido.",
        )
    try:
        geom_dict, suggested_name = parse_polygon_file(file.filename or "archivo.geojson", content)
        area_info = compute_polygon_area_utm(geom_dict)
    except (ValueError, CoordinateValidationError) as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=str(exc),
        ) from exc

    parcel_name = (
        (name or "").strip()
        or (suggested_name or "").strip()
        or (file.filename or "Parcela importada").rsplit(".", 1)[0]
    )
    parcel = Parcel(
        name=parcel_name[:180],
        description=description.strip() if description else f"Importada desde {file.filename}",
        geom_polygon=geom_dict,
        area_m2=area_info.area_m2,
        area_ha=area_info.area_ha,
        utm_epsg=area_info.utm_epsg,
        centroid_lon=area_info.centroid_lon,
        centroid_lat=area_info.centroid_lat,
        owner_id=current_user.id,
        data_origin=data_origin,
    )
    db.add(parcel)
    db.flush()
    log_audit(
        db,
        action="parcels.import_polygon",
        resource_type="parcel",
        resource_id=str(parcel.id),
        user_id=current_user.id,
        request=request,
        metadata={"filename": file.filename, "area_ha": parcel.area_ha},
    )
    db.commit()
    db.refresh(parcel)
    return _serialize_parcel(db, parcel)


@router.get("/{parcel_id}", response_model=ParcelOut)
def get_parcel(
    parcel_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ParcelOut:
    parcel = _get_parcel_or_404(db, parcel_id)
    assert_can_view_parcel(current_user, parcel)
    return _serialize_parcel(db, parcel)


@router.patch("/{parcel_id}", response_model=ParcelOut)
def update_parcel(
    parcel_id: uuid.UUID,
    request: Request,
    payload: ParcelUpdate,
    current_user: User = Depends(require_roles(ROLE_ADMIN, ROLE_TECNICO)),
    db: Session = Depends(get_db),
) -> ParcelOut:
    parcel = _get_parcel_or_404(db, parcel_id)

    if payload.name is not None:
        parcel.name = payload.name.strip()
    if payload.description is not None:
        parcel.description = payload.description.strip() or None
    if payload.owner_id is not None:
        if db.get(User, payload.owner_id) is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="El usuario propietario especificado no existe.",
            )
        parcel.owner_id = payload.owner_id
    if payload.data_origin is not None:
        parcel.data_origin = payload.data_origin
    if payload.geometry is not None:
        try:
            poly = parse_polygon_geojson(payload.geometry)
            area_info = compute_polygon_area_utm(poly)
        except CoordinateValidationError as exc:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail=str(exc),
            ) from exc
        parcel.geom_polygon = dict(mapping(poly))
        parcel.area_m2 = area_info.area_m2
        parcel.area_ha = area_info.area_ha
        parcel.utm_epsg = area_info.utm_epsg
        parcel.centroid_lon = area_info.centroid_lon
        parcel.centroid_lat = area_info.centroid_lat

    log_audit(
        db,
        action="parcels.update",
        resource_type="parcel",
        resource_id=str(parcel.id),
        user_id=current_user.id,
        request=request,
        metadata={"name": parcel.name, "area_ha": parcel.area_ha},
    )
    db.commit()
    db.refresh(parcel)
    return _serialize_parcel(db, parcel)


@router.delete("/{parcel_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_parcel(
    parcel_id: uuid.UUID,
    request: Request,
    current_user: User = Depends(require_roles(ROLE_ADMIN, ROLE_TECNICO)),
    db: Session = Depends(get_db),
) -> None:
    parcel = _get_parcel_or_404(db, parcel_id)
    parcel_name = parcel.name

    # Recolectar rutas de artefactos en disco asociados antes del borrado en cascada
    dem_dirs = [
        Path(d.file_path).parent
        for d in db.scalars(select(DEM).where(DEM.parcel_id == parcel_id)).all()
    ]
    sim_ids = db.scalars(select(Simulation.id).where(Simulation.parcel_id == parcel_id)).all()
    sim_dirs = [Path(settings.storage_dir) / "simulations" / str(sim_id) for sim_id in sim_ids]
    report_paths = db.scalars(select(Report.file_path).where(Report.parcel_id == parcel_id)).all()
    report_files = [Path(r_path) for r_path in report_paths]

    db.delete(parcel)
    log_audit(
        db,
        action="parcels.delete",
        resource_type="parcel",
        resource_id=str(parcel_id),
        user_id=current_user.id,
        request=request,
        metadata={"name": parcel_name},
    )
    db.commit()

    for folder in (*dem_dirs, *sim_dirs):
        if folder.exists():
            shutil.rmtree(folder, ignore_errors=True)
    for rep_file in report_files:
        if rep_file.exists():
            rep_file.unlink(missing_ok=True)


@router.get("/{parcel_id}/points", response_model=list[ElevationPointOut])
def list_parcel_points(
    parcel_id: uuid.UUID,
    limit: int = 2000,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[ElevationPointOut]:
    parcel = _get_parcel_or_404(db, parcel_id)
    assert_can_view_parcel(current_user, parcel)
    safe_limit = max(1, min(limit, 10000))
    pts = db.scalars(
        select(ElevationPoint)
        .where(ElevationPoint.parcel_id == parcel_id)
        .order_by(ElevationPoint.created_at.desc())
        .limit(safe_limit)
    ).all()
    return [ElevationPointOut.model_validate(pt) for pt in pts]


@router.post(
    "/{parcel_id}/points",
    response_model=ElevationPointOut,
    status_code=status.HTTP_201_CREATED,
)
def add_elevation_point(
    parcel_id: uuid.UUID,
    payload: ElevationPointCreate,
    _: User = Depends(require_roles(ROLE_ADMIN, ROLE_TECNICO)),
    db: Session = Depends(get_db),
) -> ElevationPointOut:
    _get_parcel_or_404(db, parcel_id)
    try:
        v_lat, v_lon, v_elev = validate_coordinate(
            lat=payload.lat, lon=payload.lon, elevation_m=payload.elevation_m
        )
        assert v_elev is not None
    except CoordinateValidationError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)
        ) from exc

    point = ElevationPoint(
        parcel_id=parcel_id,
        geom_point=dict(mapping(Point(v_lon, v_lat))),
        lat=v_lat,
        lon=v_lon,
        elevation_m=v_elev,
        source_format="manual",
        data_origin=payload.data_origin,
    )
    db.add(point)
    db.commit()
    db.refresh(point)
    return ElevationPointOut.model_validate(point)


@router.post(
    "/{parcel_id}/points/batch",
    response_model=list[ElevationPointOut],
    status_code=status.HTTP_201_CREATED,
)
def add_elevation_points_batch(
    parcel_id: uuid.UUID,
    payload: ElevationPointBatchCreate,
    _: User = Depends(require_roles(ROLE_ADMIN, ROLE_TECNICO)),
    db: Session = Depends(get_db),
) -> list[ElevationPointOut]:
    _get_parcel_or_404(db, parcel_id)
    created: list[ElevationPoint] = []
    for item in payload.points:
        try:
            v_lat, v_lon, v_elev = validate_coordinate(
                lat=item.lat, lon=item.lon, elevation_m=item.elevation_m
            )
            assert v_elev is not None
        except CoordinateValidationError as exc:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)
            ) from exc
        pt = ElevationPoint(
            parcel_id=parcel_id,
            geom_point=dict(mapping(Point(v_lon, v_lat))),
            lat=v_lat,
            lon=v_lon,
            elevation_m=v_elev,
            source_format="manual_batch",
            data_origin=item.data_origin,
        )
        db.add(pt)
        created.append(pt)
    db.commit()
    for pt in created:
        db.refresh(pt)
    return [ElevationPointOut.model_validate(pt) for pt in created]


@router.post("/{parcel_id}/points/import", response_model=ImportSummaryOut)
async def import_elevation_points(
    parcel_id: uuid.UUID,
    request: Request,
    file: UploadFile = File(...),
    data_origin: str = Form(default="measured"),
    current_user: User = Depends(require_roles(ROLE_ADMIN, ROLE_TECNICO)),
    db: Session = Depends(get_db),
) -> ImportSummaryOut:
    _get_parcel_or_404(db, parcel_id)
    content = await file.read()
    if len(content) > settings.max_upload_bytes:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail=(
                f"El archivo excede el tamaño máximo permitido ({settings.max_upload_size_mb} MB)."
            ),
        )
    if data_origin not in {"measured", "synthetic_demo", "estimated"}:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="data_origin debe ser measured, synthetic_demo o estimated.",
        )

    try:
        parsed = parse_elevation_points_file(file.filename or "archivo.csv", content)
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=str(exc),
        ) from exc

    for pt in parsed.points:
        db.add(
            ElevationPoint(
                parcel_id=parcel_id,
                geom_point=dict(mapping(Point(pt.lon, pt.lat))),
                lat=pt.lat,
                lon=pt.lon,
                elevation_m=pt.elevation_m,
                source_format=parsed.source_format,
                data_origin=data_origin,
            )
        )

    log_audit(
        db,
        action="parcels.import_points",
        resource_type="parcel",
        resource_id=str(parcel_id),
        user_id=current_user.id,
        request=request,
        metadata={
            "filename": file.filename,
            "format": parsed.source_format,
            "imported": len(parsed.points),
            "rejected": parsed.rejected_count,
        },
    )
    db.commit()

    return ImportSummaryOut(
        source_format=parsed.source_format,
        total_rows=parsed.total_rows,
        imported_count=len(parsed.points),
        rejected_count=parsed.rejected_count,
        errors=parsed.errors,
    )


@router.delete("/{parcel_id}/points/{point_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_elevation_point(
    parcel_id: uuid.UUID,
    point_id: uuid.UUID,
    _: User = Depends(require_roles(ROLE_ADMIN, ROLE_TECNICO)),
    db: Session = Depends(get_db),
) -> None:
    point = db.scalar(
        select(ElevationPoint).where(
            ElevationPoint.id == point_id,
            ElevationPoint.parcel_id == parcel_id,
        )
    )
    if point is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Punto no encontrado.")
    db.delete(point)
    db.commit()
