"""Servicios de agronomía: resolución HSG/CN compuesto y auditoría en parcel_history (RF-03)."""

from __future__ import annotations

import uuid
from typing import Any

from hydrology_engine.cn_mapping import (
    DEFAULT_CN_RULES,
    compute_composite_cn,
    lookup_cn,
    resolve_practice_key,
)
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import (
    AgriculturalPractice,
    CNLookupEntry,
    LandCover,
    Parcel,
    ParcelHistory,
    SoilProperty,
)


def ensure_default_cn_table(db: Session) -> None:
    """Si la tabla cn_lookup_table está vacía, inserta las reglas NRCS TR-55 por defecto."""
    existing = db.scalar(select(CNLookupEntry.id).limit(1))
    if existing is not None:
        return
    for rule in DEFAULT_CN_RULES:
        db.add(
            CNLookupEntry(
                surface_condition=rule.surface_condition,
                practice=rule.practice,
                hsg_group=rule.hsg_group,
                cn_value=rule.cn_value,
                description=rule.description,
                is_default=True,
            )
        )
    db.flush()


def record_parcel_history(
    db: Session,
    *,
    parcel_id: uuid.UUID,
    user_id: uuid.UUID | None,
    entity_type: str,
    field_name: str,
    old_value: Any,
    new_value: Any,
) -> None:
    db.add(
        ParcelHistory(
            parcel_id=parcel_id,
            user_id=user_id,
            entity_type=entity_type,
            field_name=field_name,
            old_value=old_value,
            new_value=new_value,
        )
    )


def _get_custom_cn_tuples(db: Session) -> list[tuple[str, str, str, int]]:
    ensure_default_cn_table(db)
    rows = db.scalars(select(CNLookupEntry)).all()
    return [(r.surface_condition, r.practice, r.hsg_group, r.cn_value) for r in rows]


def compute_parcel_agronomy(db: Session, parcel: Parcel) -> tuple[str, str, float, list[str]]:
    """Determina HSG dominante, clave de práctica, CN compuesto y advertencias de la parcela.

    También sincroniza el campo `resolved_cn` de cada cobertura según la tabla CN actual.
    """
    warnings: list[str] = []
    soils = db.scalars(select(SoilProperty).where(SoilProperty.parcel_id == parcel.id)).all()
    covers = db.scalars(select(LandCover).where(LandCover.parcel_id == parcel.id)).all()
    practice_obj = db.scalar(
        select(AgriculturalPractice).where(AgriculturalPractice.parcel_id == parcel.id)
    )

    practice_key = (
        resolve_practice_key(
            tillage_type=practice_obj.tillage_type,
            has_terraces=practice_obj.has_terraces,
            contour_farming=practice_obj.contour_farming,
        )
        if practice_obj is not None
        else "convencional"
    )

    cn_table = _get_custom_cn_tuples(db)

    if not soils:
        dominant_hsg = "C"
        warnings.append(
            "No hay suelos registrados en la parcela; se usa HSG='C' por defecto para estimar CN."
        )
        soil_weights: list[tuple[float, str]] = [(1.0, "C")]
    else:
        total_soil_f = sum(s.area_fraction for s in soils)
        if abs(total_soil_f - 1.0) > 0.05:
            warnings.append(
                f"La suma de fracciones de suelo es {total_soil_f:.2f} (se normalizará a 1.0)."
            )
        # HSG dominante por mayor fracción acumulada
        hsg_totals: dict[str, float] = {}
        for s in soils:
            hsg_totals[s.hsg_group] = hsg_totals.get(s.hsg_group, 0.0) + s.area_fraction
        dominant_hsg = max(hsg_totals.items(), key=lambda kv: kv[1])[0]
        soil_weights = [(s.area_fraction, s.hsg_group) for s in soils]

    if not covers:
        warnings.append(
            "No hay coberturas/cultivos registrados; se estima CN con vegetación convencional."
        )
        items = [
            (
                w,
                float(
                    lookup_cn(
                        surface_condition="vegetacion",
                        hsg_group=hsg,
                        practice=practice_key,
                        custom_table=cn_table,
                    )
                ),
            )
            for w, hsg in soil_weights
        ]
        composite_cn = compute_composite_cn(items)
        return dominant_hsg, practice_key, composite_cn, warnings

    total_cov_f = sum(c.area_fraction for c in covers)
    if abs(total_cov_f - 1.0) > 0.05:
        warnings.append(
            f"La suma de fracciones de cobertura es {total_cov_f:.2f} (se normalizará a 1.0)."
        )

    # Calcular CN ponderado cruzando coberturas x suelos
    weighted_items: list[tuple[float, float]] = []
    for cov in covers:
        # CN representativo de la cobertura sobre el HSG dominante
        dom_cn = lookup_cn(
            surface_condition=cov.surface_condition,
            hsg_group=dominant_hsg,
            practice=practice_key,
            custom_table=cn_table,
        )
        if cov.resolved_cn != dom_cn:
            cov.resolved_cn = dom_cn

        for s_weight, hsg in soil_weights:
            cn_val = lookup_cn(
                surface_condition=cov.surface_condition,
                hsg_group=hsg,
                practice=practice_key,
                custom_table=cn_table,
            )
            weighted_items.append((cov.area_fraction * s_weight, float(cn_val)))

    composite_cn = compute_composite_cn(weighted_items)
    return dominant_hsg, practice_key, composite_cn, warnings
