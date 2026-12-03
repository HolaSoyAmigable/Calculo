"""Endpoints REST de agronomía (suelo, cobertura, prácticas, historial y tabla CN - RF-03)."""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, HTTPException, Request, status
from hydrology_engine.cn_mapping import infer_hsg_from_texture
from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from app.core.rbac import (
    ROLE_ADMIN,
    ROLE_TECNICO,
    assert_can_view_parcel,
    get_current_user,
    require_roles,
)
from app.db.models import (
    AgriculturalPractice,
    CNLookupEntry,
    LandCover,
    Parcel,
    ParcelHistory,
    SoilProperty,
    User,
)
from app.db.session import get_db
from app.schemas.agriculture import (
    CNLookupCreate,
    CNLookupOut,
    CNLookupUpdate,
    LandCoverCreate,
    LandCoverOut,
    ParcelAgronomySummary,
    ParcelHistoryOut,
    PracticeOut,
    PracticeUpsert,
    SoilCreate,
    SoilOut,
)
from app.services.agronomy_service import (
    compute_parcel_agronomy,
    ensure_default_cn_table,
    record_parcel_history,
)
from app.services.audit import log_audit

router = APIRouter(tags=["Características Agrícolas y CN"])


def _get_parcel_or_404(db: Session, parcel_id: uuid.UUID) -> Parcel:
    parcel = db.get(Parcel, parcel_id)
    if parcel is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Parcela no encontrada.")
    return parcel


@router.get("/parcels/{parcel_id}/agronomy", response_model=ParcelAgronomySummary)
def get_parcel_agronomy(
    parcel_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ParcelAgronomySummary:
    parcel = _get_parcel_or_404(db, parcel_id)
    assert_can_view_parcel(current_user, parcel)

    dom_hsg, practice_key, composite_cn, warnings = compute_parcel_agronomy(db, parcel)
    db.commit()

    soils = db.scalars(select(SoilProperty).where(SoilProperty.parcel_id == parcel_id)).all()
    covers = db.scalars(select(LandCover).where(LandCover.parcel_id == parcel_id)).all()
    practice = db.scalar(
        select(AgriculturalPractice).where(AgriculturalPractice.parcel_id == parcel_id)
    )

    return ParcelAgronomySummary(
        parcel_id=parcel_id,
        dominant_hsg=dom_hsg,
        practice_key=practice_key,
        composite_cn=composite_cn,
        soils=[SoilOut.model_validate(s) for s in soils],
        land_covers=[LandCoverOut.model_validate(c) for c in covers],
        practice=PracticeOut.model_validate(practice) if practice else None,
        warnings=warnings,
    )


@router.post(
    "/parcels/{parcel_id}/soil",
    response_model=SoilOut,
    status_code=status.HTTP_201_CREATED,
)
def add_parcel_soil(
    parcel_id: uuid.UUID,
    payload: SoilCreate,
    current_user: User = Depends(require_roles(ROLE_ADMIN, ROLE_TECNICO)),
    db: Session = Depends(get_db),
) -> SoilOut:
    parcel = _get_parcel_or_404(db, parcel_id)
    def_hsg, def_infil, def_perm = infer_hsg_from_texture(payload.texture)

    soil = SoilProperty(
        parcel_id=parcel_id,
        texture=payload.texture,
        hsg_group=payload.hsg_group or def_hsg,
        infiltration_rate_mm_h=(
            payload.infiltration_rate_mm_h
            if payload.infiltration_rate_mm_h is not None
            else def_infil
        ),
        permeability_cm_h=(
            payload.permeability_cm_h if payload.permeability_cm_h is not None else def_perm
        ),
        area_fraction=payload.area_fraction,
        notes=payload.notes,
    )
    db.add(soil)
    db.flush()
    record_parcel_history(
        db,
        parcel_id=parcel_id,
        user_id=current_user.id,
        entity_type="soil",
        field_name="create",
        old_value=None,
        new_value={
            "texture": soil.texture,
            "hsg_group": soil.hsg_group,
            "area_fraction": soil.area_fraction,
            "infiltration_rate_mm_h": soil.infiltration_rate_mm_h,
        },
    )
    compute_parcel_agronomy(db, parcel)
    db.commit()
    db.refresh(soil)
    return SoilOut.model_validate(soil)


@router.delete("/parcels/{parcel_id}/soil/{soil_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_parcel_soil(
    parcel_id: uuid.UUID,
    soil_id: uuid.UUID,
    current_user: User = Depends(require_roles(ROLE_ADMIN, ROLE_TECNICO)),
    db: Session = Depends(get_db),
) -> None:
    parcel = _get_parcel_or_404(db, parcel_id)
    soil = db.scalar(
        select(SoilProperty).where(SoilProperty.id == soil_id, SoilProperty.parcel_id == parcel_id)
    )
    if soil is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Suelo no encontrado.")

    record_parcel_history(
        db,
        parcel_id=parcel_id,
        user_id=current_user.id,
        entity_type="soil",
        field_name="delete",
        old_value={"texture": soil.texture, "hsg_group": soil.hsg_group},
        new_value=None,
    )
    db.delete(soil)
    db.flush()
    compute_parcel_agronomy(db, parcel)
    db.commit()


@router.post(
    "/parcels/{parcel_id}/land-cover",
    response_model=LandCoverOut,
    status_code=status.HTTP_201_CREATED,
)
def add_parcel_land_cover(
    parcel_id: uuid.UUID,
    payload: LandCoverCreate,
    current_user: User = Depends(require_roles(ROLE_ADMIN, ROLE_TECNICO)),
    db: Session = Depends(get_db),
) -> LandCoverOut:
    parcel = _get_parcel_or_404(db, parcel_id)
    cover = LandCover(
        parcel_id=parcel_id,
        crop_type=payload.crop_type.strip(),
        surface_condition=payload.surface_condition,
        vegetation_cover_pct=payload.vegetation_cover_pct,
        area_fraction=payload.area_fraction,
        resolved_cn=80,
    )
    db.add(cover)
    db.flush()
    compute_parcel_agronomy(db, parcel)
    record_parcel_history(
        db,
        parcel_id=parcel_id,
        user_id=current_user.id,
        entity_type="land_cover",
        field_name="create",
        old_value=None,
        new_value={
            "crop_type": cover.crop_type,
            "surface_condition": cover.surface_condition,
            "area_fraction": cover.area_fraction,
            "resolved_cn": cover.resolved_cn,
        },
    )
    db.commit()
    db.refresh(cover)
    return LandCoverOut.model_validate(cover)


@router.delete("/parcels/{parcel_id}/land-cover/{cover_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_parcel_land_cover(
    parcel_id: uuid.UUID,
    cover_id: uuid.UUID,
    current_user: User = Depends(require_roles(ROLE_ADMIN, ROLE_TECNICO)),
    db: Session = Depends(get_db),
) -> None:
    parcel = _get_parcel_or_404(db, parcel_id)
    cover = db.scalar(
        select(LandCover).where(LandCover.id == cover_id, LandCover.parcel_id == parcel_id)
    )
    if cover is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Cobertura no encontrada."
        )

    record_parcel_history(
        db,
        parcel_id=parcel_id,
        user_id=current_user.id,
        entity_type="land_cover",
        field_name="delete",
        old_value={"crop_type": cover.crop_type, "surface_condition": cover.surface_condition},
        new_value=None,
    )
    db.delete(cover)
    db.flush()
    compute_parcel_agronomy(db, parcel)
    db.commit()


@router.put("/parcels/{parcel_id}/practices", response_model=PracticeOut)
def upsert_parcel_practices(
    parcel_id: uuid.UUID,
    payload: PracticeUpsert,
    current_user: User = Depends(require_roles(ROLE_ADMIN, ROLE_TECNICO)),
    db: Session = Depends(get_db),
) -> PracticeOut:
    parcel = _get_parcel_or_404(db, parcel_id)
    practice = db.scalar(
        select(AgriculturalPractice).where(AgriculturalPractice.parcel_id == parcel_id)
    )
    old_snapshot = (
        {
            "tillage_type": practice.tillage_type,
            "has_terraces": practice.has_terraces,
            "contour_farming": practice.contour_farming,
        }
        if practice
        else None
    )

    if practice is None:
        practice = AgriculturalPractice(
            parcel_id=parcel_id,
            tillage_type=payload.tillage_type,
            has_terraces=payload.has_terraces,
            contour_farming=payload.contour_farming,
            notes=payload.notes,
        )
        db.add(practice)
    else:
        practice.tillage_type = payload.tillage_type
        practice.has_terraces = payload.has_terraces
        practice.contour_farming = payload.contour_farming
        practice.notes = payload.notes

    db.flush()
    record_parcel_history(
        db,
        parcel_id=parcel_id,
        user_id=current_user.id,
        entity_type="practices",
        field_name="update",
        old_value=old_snapshot,
        new_value={
            "tillage_type": practice.tillage_type,
            "has_terraces": practice.has_terraces,
            "contour_farming": practice.contour_farming,
        },
    )
    compute_parcel_agronomy(db, parcel)
    db.commit()
    db.refresh(practice)
    return PracticeOut.model_validate(practice)


@router.get("/parcels/{parcel_id}/history", response_model=list[ParcelHistoryOut])
def list_parcel_history(
    parcel_id: uuid.UUID,
    limit: int = 100,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[ParcelHistoryOut]:
    parcel = _get_parcel_or_404(db, parcel_id)
    assert_can_view_parcel(current_user, parcel)
    rows = db.scalars(
        select(ParcelHistory)
        .where(ParcelHistory.parcel_id == parcel_id)
        .order_by(desc(ParcelHistory.changed_at))
        .limit(max(1, min(limit, 300)))
    ).all()
    return [
        ParcelHistoryOut(
            id=r.id,
            parcel_id=r.parcel_id,
            user_id=r.user_id,
            user_name=r.user.full_name if r.user else "Sistema",
            entity_type=r.entity_type,
            field_name=r.field_name,
            old_value=r.old_value,
            new_value=r.new_value,
            changed_at=r.changed_at,
        )
        for r in rows
    ]


@router.get("/cn-table", response_model=list[CNLookupOut])
def list_cn_table(
    _: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[CNLookupOut]:
    ensure_default_cn_table(db)
    db.commit()
    entries = db.scalars(
        select(CNLookupEntry).order_by(
            CNLookupEntry.surface_condition, CNLookupEntry.practice, CNLookupEntry.hsg_group
        )
    ).all()
    return [CNLookupOut.model_validate(e) for e in entries]


@router.post("/cn-table", response_model=CNLookupOut, status_code=status.HTTP_201_CREATED)
def create_cn_entry(
    request: Request,
    payload: CNLookupCreate,
    admin: User = Depends(require_roles(ROLE_ADMIN)),
    db: Session = Depends(get_db),
) -> CNLookupOut:
    entry = CNLookupEntry(
        surface_condition=payload.surface_condition,
        practice=payload.practice,
        hsg_group=payload.hsg_group,
        cn_value=payload.cn_value,
        description=payload.description,
        is_default=False,
    )
    db.add(entry)
    db.flush()
    log_audit(
        db,
        action="cn_table.create",
        resource_type="cn_lookup_entry",
        resource_id=str(entry.id),
        user_id=admin.id,
        request=request,
        metadata=payload.model_dump(),
    )
    db.commit()
    db.refresh(entry)
    return CNLookupOut.model_validate(entry)


@router.patch("/cn-table/{entry_id}", response_model=CNLookupOut)
def update_cn_entry(
    entry_id: int,
    request: Request,
    payload: CNLookupUpdate,
    admin: User = Depends(require_roles(ROLE_ADMIN)),
    db: Session = Depends(get_db),
) -> CNLookupOut:
    entry = db.get(CNLookupEntry, entry_id)
    if entry is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Regla CN no encontrada.")
    old_cn = entry.cn_value
    entry.cn_value = payload.cn_value
    if payload.description is not None:
        entry.description = payload.description
    log_audit(
        db,
        action="cn_table.update",
        resource_type="cn_lookup_entry",
        resource_id=str(entry.id),
        user_id=admin.id,
        request=request,
        metadata={"old_cn": old_cn, "new_cn": entry.cn_value},
    )
    db.commit()
    db.refresh(entry)
    return CNLookupOut.model_validate(entry)
