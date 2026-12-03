"""Endpoints REST de estaciones meteorológicas y precipitación pluvial (RF-04)."""

from __future__ import annotations

import uuid
from collections import defaultdict
from typing import Literal

from fastapi import APIRouter, Depends, File, Form, HTTPException, Request, UploadFile, status
from shapely.geometry import Point, mapping
from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.rbac import (
    ROLE_ADMIN,
    ROLE_TECNICO,
    assert_can_view_parcel,
    get_current_user,
    require_roles,
)
from app.db.models import Parcel, RainfallEvent, User, WeatherStation
from app.db.session import get_db
from app.schemas.parcel import ImportSummaryOut
from app.schemas.rainfall import (
    RainfallEventCreate,
    RainfallEventOut,
    RainfallSummaryBucket,
    WeatherStationCreate,
    WeatherStationOut,
)
from app.services.audit import log_audit
from app.services.rainfall_importer import parse_rainfall_file

router = APIRouter(tags=["Precipitación y Estaciones"])
settings = get_settings()


def _serialize_event(ev: RainfallEvent) -> RainfallEventOut:
    return RainfallEventOut(
        id=ev.id,
        station_id=ev.station_id,
        station_name=ev.station.name if ev.station else None,
        parcel_id=ev.parcel_id,
        name=ev.name,
        total_depth_mm=ev.total_depth_mm,
        intensity_mm_h=ev.intensity_mm_h,
        duration_min=ev.duration_min,
        start_time=ev.start_time,
        end_time=ev.end_time,
        distribution_type=ev.distribution_type,
        source_format=ev.source_format,
        data_origin=ev.data_origin,
        created_at=ev.created_at,
    )


@router.get("/weather-stations", response_model=list[WeatherStationOut])
def list_weather_stations(
    _: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[WeatherStationOut]:
    stations = db.scalars(select(WeatherStation).order_by(WeatherStation.name)).all()
    return [WeatherStationOut.model_validate(s) for s in stations]


@router.post(
    "/weather-stations",
    response_model=WeatherStationOut,
    status_code=status.HTTP_201_CREATED,
)
def create_weather_station(
    request: Request,
    payload: WeatherStationCreate,
    current_user: User = Depends(require_roles(ROLE_ADMIN, ROLE_TECNICO)),
    db: Session = Depends(get_db),
) -> WeatherStationOut:
    code = payload.code.strip().upper()
    if db.scalar(select(WeatherStation).where(WeatherStation.code == code)) is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Ya existe una estación con código '{code}'.",
        )
    station = WeatherStation(
        name=payload.name.strip(),
        code=code,
        geom_point=dict(mapping(Point(payload.lon, payload.lat))),
        lat=payload.lat,
        lon=payload.lon,
        elevation_m=payload.elevation_m,
        data_origin=payload.data_origin,
    )
    db.add(station)
    db.flush()
    log_audit(
        db,
        action="weather_stations.create",
        resource_type="weather_station",
        resource_id=str(station.id),
        user_id=current_user.id,
        request=request,
        metadata={"code": code, "name": station.name},
    )
    db.commit()
    db.refresh(station)
    return WeatherStationOut.model_validate(station)


@router.get("/rainfall-events", response_model=list[RainfallEventOut])
def list_rainfall_events(
    station_id: uuid.UUID | None = None,
    parcel_id: uuid.UUID | None = None,
    year: int | None = None,
    month: int | None = None,
    limit: int = 500,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[RainfallEventOut]:
    if parcel_id is not None:
        parcel = db.get(Parcel, parcel_id)
        if parcel is not None:
            assert_can_view_parcel(current_user, parcel)

    stmt = select(RainfallEvent).order_by(desc(RainfallEvent.start_time))
    if station_id is not None:
        stmt = stmt.where(RainfallEvent.station_id == station_id)
    if parcel_id is not None:
        stmt = stmt.where(RainfallEvent.parcel_id == parcel_id)

    safe_limit = max(1, min(limit, 2000))
    if year is None and month is None:
        events = list(db.scalars(stmt.limit(safe_limit)).all())
    else:
        events = list(db.scalars(stmt).all())
        if year is not None:
            events = [e for e in events if e.start_time.year == year]
        if month is not None:
            events = [e for e in events if e.start_time.month == month]
        events = events[:safe_limit]
    return [_serialize_event(e) for e in events]


@router.post(
    "/rainfall-events",
    response_model=RainfallEventOut,
    status_code=status.HTTP_201_CREATED,
)
def create_rainfall_event(
    request: Request,
    payload: RainfallEventCreate,
    current_user: User = Depends(require_roles(ROLE_ADMIN, ROLE_TECNICO)),
    db: Session = Depends(get_db),
) -> RainfallEventOut:
    if payload.station_id is not None and db.get(WeatherStation, payload.station_id) is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Estación meteorológica no encontrada."
        )
    if payload.parcel_id is not None and db.get(Parcel, payload.parcel_id) is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Parcela no encontrada.")
    assert payload.intensity_mm_h is not None and payload.duration_min is not None
    event = RainfallEvent(
        station_id=payload.station_id,
        parcel_id=payload.parcel_id,
        name=(payload.name or "").strip() or f"Lluvia {payload.start_time.strftime('%Y-%m-%d')}",
        total_depth_mm=payload.total_depth_mm,
        intensity_mm_h=payload.intensity_mm_h,
        duration_min=payload.duration_min,
        start_time=payload.start_time,
        end_time=payload.end_time,
        distribution_type=payload.distribution_type,
        source_format="manual",
        data_origin=payload.data_origin,
    )
    db.add(event)
    db.flush()
    log_audit(
        db,
        action="rainfall.create",
        resource_type="rainfall_event",
        resource_id=str(event.id),
        user_id=current_user.id,
        request=request,
        metadata={"depth_mm": event.total_depth_mm, "intensity_mm_h": event.intensity_mm_h},
    )
    db.commit()
    db.refresh(event)
    return _serialize_event(event)


@router.post("/rainfall-events/import", response_model=ImportSummaryOut)
async def import_rainfall_events(
    request: Request,
    file: UploadFile = File(...),
    station_id: uuid.UUID | None = Form(default=None),
    parcel_id: uuid.UUID | None = Form(default=None),
    data_origin: str = Form(default="measured"),
    current_user: User = Depends(require_roles(ROLE_ADMIN, ROLE_TECNICO)),
    db: Session = Depends(get_db),
) -> ImportSummaryOut:
    if station_id is not None and db.get(WeatherStation, station_id) is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Estación meteorológica no encontrada."
        )
    if parcel_id is not None and db.get(Parcel, parcel_id) is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Parcela no encontrada.")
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
        parsed = parse_rainfall_file(
            file.filename or "lluvias.csv",
            content,
            station_id=station_id,
            parcel_id=parcel_id,
            data_origin=data_origin,
        )
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)
        ) from exc

    for item in parsed.events:
        assert item.intensity_mm_h is not None and item.duration_min is not None
        db.add(
            RainfallEvent(
                station_id=item.station_id,
                parcel_id=item.parcel_id,
                name=item.name,
                total_depth_mm=item.total_depth_mm,
                intensity_mm_h=item.intensity_mm_h,
                duration_min=item.duration_min,
                start_time=item.start_time,
                end_time=item.end_time,
                distribution_type=item.distribution_type,
                source_format=parsed.source_format,
                data_origin=item.data_origin,
            )
        )

    log_audit(
        db,
        action="rainfall.import",
        resource_type="rainfall_event",
        user_id=current_user.id,
        request=request,
        metadata={
            "filename": file.filename,
            "imported": len(parsed.events),
            "rejected": parsed.rejected_count,
        },
    )
    db.commit()

    return ImportSummaryOut(
        source_format=parsed.source_format,
        total_rows=parsed.total_rows,
        imported_count=len(parsed.events),
        rejected_count=parsed.rejected_count,
        errors=parsed.errors,
    )


@router.get("/rainfall-events/summary", response_model=list[RainfallSummaryBucket])
def rainfall_summary(
    group_by: Literal["day", "month", "year"] = "month",
    station_id: uuid.UUID | None = None,
    parcel_id: uuid.UUID | None = None,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[RainfallSummaryBucket]:
    if parcel_id is not None:
        parcel = db.get(Parcel, parcel_id)
        if parcel is not None:
            assert_can_view_parcel(current_user, parcel)

    stmt = select(RainfallEvent).order_by(RainfallEvent.start_time)
    if station_id is not None:
        stmt = stmt.where(RainfallEvent.station_id == station_id)
    if parcel_id is not None:
        stmt = stmt.where(RainfallEvent.parcel_id == parcel_id)

    events = db.scalars(stmt).all()
    buckets: dict[str, list[RainfallEvent]] = defaultdict(list)
    for ev in events:
        if group_by == "day":
            key = ev.start_time.strftime("%Y-%m-%d")
        elif group_by == "month":
            key = ev.start_time.strftime("%Y-%m")
        else:
            key = ev.start_time.strftime("%Y")
        buckets[key].append(ev)

    summary: list[RainfallSummaryBucket] = []
    for period in sorted(buckets.keys()):
        evs = buckets[period]
        summary.append(
            RainfallSummaryBucket(
                period=period,
                event_count=len(evs),
                total_depth_mm=round(sum(e.total_depth_mm for e in evs), 2),
                avg_intensity_mm_h=round(sum(e.intensity_mm_h for e in evs) / len(evs), 2),
                max_depth_mm=round(max(e.total_depth_mm for e in evs), 2),
                max_intensity_mm_h=round(max(e.intensity_mm_h for e in evs), 2),
            )
        )
    return summary


@router.delete("/rainfall-events/{event_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_rainfall_event(
    event_id: uuid.UUID,
    _: User = Depends(require_roles(ROLE_ADMIN, ROLE_TECNICO)),
    db: Session = Depends(get_db),
) -> None:
    ev = db.get(RainfallEvent, event_id)
    if ev is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Evento de lluvia no encontrado."
        )
    db.delete(ev)
    db.commit()
