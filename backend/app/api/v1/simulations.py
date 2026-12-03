"""Endpoints REST para simulación del escurrimiento superficial y Validación #N (RF-06)."""

from __future__ import annotations

import shutil
import uuid
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, Request, status
from fastapi.responses import FileResponse, Response
from hydrology_engine import UNCERTAINTY_NOTE
from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.rbac import (
    ROLE_ADMIN,
    ROLE_ANALISTA,
    ROLE_PRODUCTOR,
    assert_can_view_parcel,
    get_current_user,
    require_roles,
)
from app.db.models import DEM, Parcel, Simulation, User
from app.db.session import get_db
from app.schemas.report import (
    CompareScenariosOut,
    CompareScenariosRequest,
    RunStandardScenariosRequest,
    ScenarioComparisonItem,
)
from app.schemas.simulation import (
    NeighborImpactOut,
    RiskEvaluateRequest,
    RiskSummaryOut,
    SimulationCreate,
    SimulationOut,
    ValidationCardOut,
)
from app.services.audit import log_audit
from app.services.map_export_service import render_cartographic_map
from app.services.risk_service import (
    detect_neighbor_impacts,
    evaluate_simulation_risk,
    load_or_evaluate_risk,
)
from app.services.simulation_service import (
    get_simulation_overlay_path,
    run_hydrological_simulation,
)

router = APIRouter(prefix="/simulations", tags=["Simulación Hidrológica"])
settings = get_settings()


def _serialize_simulation(sim: Simulation) -> SimulationOut:
    prefix = settings.api_v1_prefix
    overlay_urls: dict[str, str] = {}
    for res in sim.results:
        if res.preview_png_path:
            overlay_urls[res.layer_type] = (
                f"{prefix}/simulations/{sim.id}/overlay/{res.layer_type}.png"
            )

    return SimulationOut(
        id=sim.id,
        parcel_id=sim.parcel_id,
        dem_id=sim.dem_id,
        rainfall_event_id=sim.rainfall_event_id,
        validation_number=sim.validation_number,
        name=sim.name,
        scenario_type=sim.scenario_type,
        agricultural_period=sim.agricultural_period,
        amc_condition=sim.amc_condition,
        lambda_ratio=sim.lambda_ratio,
        tc_method=sim.tc_method,
        distribution_type=sim.distribution_type,
        parameters_json=sim.parameters_json,
        summary_metrics=sim.summary_metrics,
        hydrograph_json=sim.hydrograph_json,
        cross_section_json=sim.cross_section_json,
        warnings_json=sim.warnings_json,
        engine_version=sim.engine_version,
        status=sim.status,
        data_origin=sim.data_origin,
        uncertainty_note=UNCERTAINTY_NOTE,
        overlay_urls=overlay_urls,
        created_at=sim.created_at,
        completed_at=sim.completed_at,
    )


def _get_sim_or_404(db: Session, sim_id: uuid.UUID) -> Simulation:
    sim = db.get(Simulation, sim_id)
    if sim is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Simulación no encontrada."
        )
    return sim


@router.post("", response_model=SimulationOut, status_code=status.HTTP_201_CREATED)
def create_simulation(
    request: Request,
    payload: SimulationCreate,
    current_user: User = Depends(require_roles(ROLE_ADMIN, ROLE_ANALISTA)),
    db: Session = Depends(get_db),
) -> SimulationOut:
    parcel = db.get(Parcel, payload.parcel_id)
    if parcel is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Parcela no encontrada.")
    dem = db.get(DEM, payload.dem_id)
    if dem is None or dem.parcel_id != parcel.id:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="DEM no encontrado o no pertenece a la parcela seleccionada.",
        )

    try:
        sim = run_hydrological_simulation(
            db,
            parcel=parcel,
            dem=dem,
            payload=payload,
            user_id=current_user.id,
        )
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)
        ) from exc

    log_audit(
        db,
        action="simulations.create",
        resource_type="simulation",
        resource_id=str(sim.id),
        user_id=current_user.id,
        request=request,
        metadata={
            "parcel_id": str(parcel.id),
            "scenario_type": sim.scenario_type,
            "runoff_mm": sim.summary_metrics["scs_cn"]["runoff_mm"],
        },
    )
    db.commit()
    db.refresh(sim)
    return _serialize_simulation(sim)


@router.get("", response_model=list[SimulationOut])
def list_simulations(
    parcel_id: uuid.UUID | None = None,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[SimulationOut]:
    stmt = select(Simulation).order_by(desc(Simulation.created_at))
    if parcel_id is not None:
        parcel = db.get(Parcel, parcel_id)
        if parcel is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND, detail="Parcela no encontrada."
            )
        assert_can_view_parcel(current_user, parcel)
        stmt = stmt.where(Simulation.parcel_id == parcel_id)
    elif current_user.role.name == ROLE_PRODUCTOR:
        stmt = stmt.join(Parcel).where(Parcel.owner_id == current_user.id)

    sims = db.scalars(stmt.limit(100)).all()
    return [_serialize_simulation(s) for s in sims]


@router.post(
    "/run-standard-scenarios",
    response_model=list[SimulationOut],
    status_code=status.HTTP_201_CREATED,
)
def run_standard_scenarios(
    request: Request,
    payload: RunStandardScenariosRequest,
    current_user: User = Depends(require_roles(ROLE_ADMIN, ROLE_ANALISTA)),
    db: Session = Depends(get_db),
) -> list[SimulationOut]:
    """Ejecuta en lote los 3 escenarios predefinidos (Baja, Media, Alta) para comparación rápida."""
    parcel = db.get(Parcel, payload.parcel_id)
    if parcel is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Parcela no encontrada.")
    dem = db.get(DEM, payload.dem_id)
    if dem is None or dem.parcel_id != parcel.id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="DEM no encontrado.")

    created: list[Simulation] = []
    for sc in ("low", "medium", "high"):
        sim_req = SimulationCreate(
            parcel_id=parcel.id,
            dem_id=dem.id,
            scenario_type=sc,  # type: ignore[arg-type]
            agricultural_period=payload.agricultural_period,
            amc_condition=payload.amc_condition,
        )
        sim = run_hydrological_simulation(
            db, parcel=parcel, dem=dem, payload=sim_req, user_id=current_user.id
        )
        evaluate_simulation_risk(db, sim=sim)
        created.append(sim)

    log_audit(
        db,
        action="simulations.run_standard_scenarios",
        resource_type="parcel",
        resource_id=str(parcel.id),
        user_id=current_user.id,
        request=request,
        metadata={"count": len(created), "period": payload.agricultural_period},
    )
    db.commit()
    for s in created:
        db.refresh(s)
    return [_serialize_simulation(s) for s in created]


@router.post("/compare", response_model=CompareScenariosOut)
def compare_simulations(
    payload: CompareScenariosRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> CompareScenariosOut:
    """Compara >= 2 simulaciones: volúmenes, picos, áreas de riesgo y periodos agrícolas (RF-09)."""
    unique_ids = list(dict.fromkeys(payload.simulation_ids))
    if len(unique_ids) < 2:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Debes seleccionar al menos 2 simulaciones distintas para comparar.",
        )

    sims: list[Simulation] = []
    for sid in unique_ids:
        sim = _get_sim_or_404(db, sid)
        assert_can_view_parcel(current_user, sim.parcel)
        sims.append(sim)

    parcel_ids = {s.parcel_id for s in sims}
    if len(parcel_ids) > 1:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Todas las simulaciones a comparar deben pertenecer a la misma parcela.",
        )

    # Ordenar por precipitación ascendente para que el escenario más bajo sea la referencia base
    sims.sort(key=lambda s: float(s.parameters_json.get("precipitation_mm", 0.0)))
    base_vol = max(
        0.01, float(sims[0].summary_metrics.get("scs_cn", {}).get("runoff_volume_m3", 0.0))
    )

    items: list[ScenarioComparisonItem] = []
    period_buckets: dict[str, list[ScenarioComparisonItem]] = {}

    for s in sims:
        risk = load_or_evaluate_risk(db, s)
        m = s.summary_metrics
        scs = m["scs_cn"]
        rat = m["rational"]
        vol = float(scs["runoff_volume_m3"])
        delta_pct = round(((vol - base_vol) / base_vol) * 100.0, 1) if s.id != sims[0].id else 0.0

        item = ScenarioComparisonItem(
            simulation_id=s.id,
            validation_number=s.validation_number,
            name=s.name,
            scenario_type=s.scenario_type,
            agricultural_period=s.agricultural_period,
            amc_condition=s.amc_condition,
            precipitation_mm=float(scs["precipitation_mm"]),
            duration_min=float(s.parameters_json.get("duration_min", 60.0)),
            intensity_mm_h=float(s.parameters_json.get("intensity_mm_h", 0.0)),
            cn_adjusted=float(scs["cn_adjusted"]),
            runoff_mm=float(scs["runoff_mm"]),
            infiltration_mm=float(scs["total_infiltration_and_abstractions_mm"]),
            runoff_volume_m3=vol,
            peak_discharge_m3_s=float(m["hydrograph_peak_m3_s"]),
            rational_peak_m3_s=float(rat["peak_discharge_m3_s"]),
            ponding_area_ha=float(m["routing"]["ponding_area_ha"]),
            flood_high_risk_ha=float(risk["flood"]["high_risk_area_ha"]),
            flood_high_risk_pct=float(risk["flood"]["high_risk_pct"]),
            erosion_high_risk_ha=float(risk["erosion"]["high_risk_area_ha"]),
            erosion_high_risk_pct=float(risk["erosion"]["high_risk_pct"]),
            water_depth_m=float(m["water_depth_m"]),
            delta_runoff_vol_pct=delta_pct,
            hydrograph=s.hydrograph_json,
            created_at=s.created_at,
        )
        items.append(item)
        p_key = s.agricultural_period or "Sin periodo"
        period_buckets.setdefault(p_key, []).append(item)

    period_summary = [
        {
            "agricultural_period": p_key,
            "simulations_count": len(group),
            "avg_runoff_mm": round(sum(i.runoff_mm for i in group) / len(group), 2),
            "max_volume_m3": round(max(i.runoff_volume_m3 for i in group), 1),
            "avg_flood_high_risk_pct": round(
                sum(i.flood_high_risk_pct for i in group) / len(group), 1
            ),
        }
        for p_key, group in sorted(period_buckets.items())
    ]

    return CompareScenariosOut(
        parcel_id=sims[0].parcel_id,
        parcel_name=sims[0].parcel.name,
        baseline_simulation_id=sims[0].id,
        data_origin="estimated",
        engine_version=sims[0].engine_version,
        uncertainty_note=UNCERTAINTY_NOTE,
        items=items,
        period_summary=period_summary,
    )


@router.get("/{sim_id}", response_model=SimulationOut)
def get_simulation(
    sim_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> SimulationOut:
    sim = _get_sim_or_404(db, sim_id)
    assert_can_view_parcel(current_user, sim.parcel)
    return _serialize_simulation(sim)


@router.get("/{sim_id}/validation-card", response_model=ValidationCardOut)
def get_validation_card(
    sim_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ValidationCardOut:
    sim = _get_sim_or_404(db, sim_id)
    assert_can_view_parcel(current_user, sim.parcel)
    return ValidationCardOut(
        simulation_id=sim.id,
        validation_number=sim.validation_number,
        title=f"Validación #{sim.validation_number} · {sim.name}",
        parcel_name=sim.parcel.name,
        scenario_type=sim.scenario_type,
        data_origin=sim.data_origin,
        engine_version=sim.engine_version,
        uncertainty_note=UNCERTAINTY_NOTE,
        metrics=sim.summary_metrics,
        cross_section=sim.cross_section_json,
        hydrograph=sim.hydrograph_json,
        warnings=sim.warnings_json,
        created_at=sim.created_at,
    )


@router.get("/{sim_id}/overlay/{layer}.png")
def get_simulation_overlay_png(
    sim_id: uuid.UUID,
    layer: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> FileResponse:
    sim = _get_sim_or_404(db, sim_id)
    assert_can_view_parcel(current_user, sim.parcel)
    try:
        path = get_simulation_overlay_path(db, sim, layer)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    return FileResponse(path, media_type="image/png")


@router.post("/{sim_id}/risk", response_model=RiskSummaryOut)
def evaluate_risk_endpoint(
    sim_id: uuid.UUID,
    request: Request,
    payload: RiskEvaluateRequest,
    current_user: User = Depends(require_roles(ROLE_ADMIN, ROLE_ANALISTA)),
    db: Session = Depends(get_db),
) -> RiskSummaryOut:
    sim = _get_sim_or_404(db, sim_id)
    try:
        data = evaluate_simulation_risk(
            db,
            sim=sim,
            flood_thresholds=payload.flood_thresholds,
            erosion_thresholds=payload.erosion_thresholds,
            palette=payload.palette,
        )
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)
        ) from exc

    log_audit(
        db,
        action="simulations.evaluate_risk",
        resource_type="simulation",
        resource_id=str(sim.id),
        user_id=current_user.id,
        request=request,
        metadata={"palette": payload.palette},
    )
    db.commit()
    return RiskSummaryOut.model_validate(data)


@router.get("/{sim_id}/risk", response_model=RiskSummaryOut)
def get_risk_endpoint(
    sim_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> RiskSummaryOut:
    sim = _get_sim_or_404(db, sim_id)
    assert_can_view_parcel(current_user, sim.parcel)
    data = load_or_evaluate_risk(db, sim)
    return RiskSummaryOut.model_validate(data)


@router.get("/{sim_id}/neighbor-impacts", response_model=list[NeighborImpactOut])
def get_neighbor_impacts_endpoint(
    sim_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[NeighborImpactOut]:
    sim = _get_sim_or_404(db, sim_id)
    assert_can_view_parcel(current_user, sim.parcel)
    impacts = detect_neighbor_impacts(db, sim)
    return [NeighborImpactOut.model_validate(i) for i in impacts]


@router.get("/{sim_id}/export-map")
def export_map_endpoint(
    sim_id: uuid.UUID,
    layer: str = "flood_risk",
    format: str = "png",
    palette: str = "accessible",
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Response:
    sim = _get_sim_or_404(db, sim_id)
    assert_can_view_parcel(current_user, sim.parcel)
    try:
        content, media_type = render_cartographic_map(
            db, sim=sim, layer=layer, fmt=format.lower(), palette=palette
        )
    except (ValueError, FileNotFoundError) as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)
        ) from exc

    ext = format.lower()
    filename = f"mapa_{layer}_val{sim.validation_number}.{ext}"
    return Response(
        content=content,
        media_type=media_type,
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.delete("/{sim_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_simulation(
    sim_id: uuid.UUID,
    request: Request,
    current_user: User = Depends(require_roles(ROLE_ADMIN, ROLE_ANALISTA)),
    db: Session = Depends(get_db),
) -> None:
    sim = _get_sim_or_404(db, sim_id)
    folder = Path(settings.storage_dir) / "simulations" / str(sim.id)
    if folder.exists():
        shutil.rmtree(folder, ignore_errors=True)
    db.delete(sim)
    log_audit(
        db,
        action="simulations.delete",
        resource_type="simulation",
        resource_id=str(sim_id),
        user_id=current_user.id,
        request=request,
    )
    db.commit()
