"""Seed idempotente de roles, usuarios demo y parcela sintética en Querétaro, México.

IMPORTANTE: Todos los datos geográficos de este seed son SINTÉTICOS/DEMO para fines
académicos y están etiquetados explícitamente con data_origin='synthetic_demo'.
"""

from __future__ import annotations

import math
from datetime import UTC, datetime, timedelta

from hydrology_engine.crs import compute_polygon_area_utm
from shapely.geometry import Point, Polygon, mapping
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.rbac import (
    ROLE_ADMIN,
    ROLE_ANALISTA,
    ROLE_CONSULTA,
    ROLE_DEFINITIONS,
    ROLE_PRODUCTOR,
    ROLE_TECNICO,
)
from app.core.security import hash_password
from app.db.models import (
    DEM,
    AgriculturalPractice,
    ElevationPoint,
    LandCover,
    Parcel,
    RainfallEvent,
    Role,
    Simulation,
    SoilProperty,
    User,
    WeatherStation,
)
from app.db.session import SessionLocal
from app.schemas.simulation import SimulationCreate
from app.services.agronomy_service import compute_parcel_agronomy, ensure_default_cn_table
from app.services.dem_service import create_interpolated_dem
from app.services.hydrology_service import process_dem_hydrology
from app.services.risk_service import load_or_evaluate_risk
from app.services.simulation_service import run_hydrological_simulation

DEMO_USERS = [
    ("admin@hidroagro.demo", "Administrador HidroAgro", "Admin123!", ROLE_ADMIN),
    ("tecnico@hidroagro.demo", "Ing. Carlos Técnico", "Tecnico123!", ROLE_TECNICO),
    ("analista@hidroagro.demo", "M.I. Ana Hidróloga", "Analista123!", ROLE_ANALISTA),
    ("productor@hidroagro.demo", "José Productor Querétaro", "Productor123!", ROLE_PRODUCTOR),
    ("consulta@hidroagro.demo", "Invitado Consulta", "Consulta123!", ROLE_CONSULTA),
]

# Parcela sintética/demo en zona agrícola al norte de El Marqués, Querétaro (~18 ha)
DEMO_PARCEL_COORDS = [
    (-100.3420, 20.6620),
    (-100.3375, 20.6620),
    (-100.3375, 20.6656),
    (-100.3420, 20.6656),
    (-100.3420, 20.6620),
]

# Parcela vecina aguas abajo (sintética/demo) para demostrar RF-08 en fases posteriores
DEMO_NEIGHBOR_COORDS = [
    (-100.3420, 20.6592),
    (-100.3375, 20.6592),
    (-100.3375, 20.6620),
    (-100.3420, 20.6620),
    (-100.3420, 20.6592),
]


def _synthetic_elevation_queretaro(lon: float, lat: float) -> float:
    """Superficie topográfica sintética: ladera norte->sur con vaguada central y leve depresión."""
    nx = (lon - (-100.3420)) / 0.0045  # 0..1 Oeste->Este
    ny = (lat - 20.6620) / 0.0036  # 0..1 Sur->Norte
    # Pendiente general hacia el sur (ny=1 más alto, ny=0 más bajo)
    slope_ns = 1885.0 + 18.0 * ny
    # Valle en V suave hacia el centro (nx=0.52)
    valley = 4.8 * abs(nx - 0.52)
    # Depresión leve en la parte baja-central
    dip = -1.6 * math.exp(-(((nx - 0.52) / 0.14) ** 2 + ((ny - 0.25) / 0.14) ** 2))
    return round(slope_ns + valley + dip, 2)


def seed_database(db: Session, *, create_demo_dem: bool = False) -> None:
    # 1. Roles
    role_map: dict[str, Role] = {}
    for role_name, info in ROLE_DEFINITIONS.items():
        role = db.scalar(select(Role).where(Role.name == role_name))
        if role is None:
            perms_raw = info["permissions"]
            perms = dict(perms_raw) if isinstance(perms_raw, dict) else {}
            role = Role(
                name=role_name,
                display_name=str(info["display_name"]),
                description=str(info["description"]),
                permissions=perms,
            )
            db.add(role)
            db.flush()
        role_map[role_name] = role

    # 2. Usuarios demo
    user_map: dict[str, User] = {}
    for email, full_name, password, role_name in DEMO_USERS:
        user = db.scalar(select(User).where(User.email == email))
        if user is None:
            user = User(
                email=email,
                full_name=full_name,
                password_hash=hash_password(password),
                role_id=role_map[role_name].id,
                is_active=True,
            )
            db.add(user)
            db.flush()
        user_map[role_name] = user

    # 3. Parcela principal sintética/demo (Querétaro)
    parcel_name = "Parcela Demo Querétaro — El Marqués (Sintética)"
    existing_parcel = db.scalar(select(Parcel).where(Parcel.name == parcel_name))
    if existing_parcel is None:
        poly = Polygon(DEMO_PARCEL_COORDS)
        area = compute_polygon_area_utm(poly)
        parcel = Parcel(
            name=parcel_name,
            description=(
                "DATO SINTÉTICO/DEMO: Parcela agrícola demostrativa en Querétaro, México, "
                "con topografía de ladera y cauce central para validar el flujo completo."
            ),
            geom_polygon=dict(mapping(poly)),
            area_m2=area.area_m2,
            area_ha=area.area_ha,
            utm_epsg=area.utm_epsg,
            centroid_lon=area.centroid_lon,
            centroid_lat=area.centroid_lat,
            owner_id=user_map[ROLE_PRODUCTOR].id,
            data_origin="synthetic_demo",
        )
        db.add(parcel)
        db.flush()

        # Malla de 7x7 = 49 puntos sintéticos de elevación
        for iy in range(7):
            for ix in range(7):
                lon = round(-100.3418 + (0.0041 * ix / 6.0), 6)
                lat = round(20.6622 + (0.0032 * iy / 6.0), 6)
                elev = _synthetic_elevation_queretaro(lon, lat)
                db.add(
                    ElevationPoint(
                        parcel_id=parcel.id,
                        geom_point=dict(mapping(Point(lon, lat))),
                        lon=lon,
                        lat=lat,
                        elevation_m=elev,
                        source_format="seed_demo",
                        data_origin="synthetic_demo",
                    )
                )

    # 4. Parcela vecina aguas abajo (sintética/demo)
    neighbor_name = "Parcela Vecina Sur — Querétaro (Sintética)"
    if db.scalar(select(Parcel).where(Parcel.name == neighbor_name)) is None:
        n_poly = Polygon(DEMO_NEIGHBOR_COORDS)
        n_area = compute_polygon_area_utm(n_poly)
        db.add(
            Parcel(
                name=neighbor_name,
                description=(
                    "DATO SINTÉTICO/DEMO: Parcela colindante al sur (aguas abajo) "
                    "para pruebas de afectación por escurrimientos vecinos."
                ),
                geom_polygon=dict(mapping(n_poly)),
                area_m2=n_area.area_m2,
                area_ha=n_area.area_ha,
                utm_epsg=n_area.utm_epsg,
                centroid_lon=n_area.centroid_lon,
                centroid_lat=n_area.centroid_lat,
                owner_id=user_map[ROLE_TECNICO].id,
                data_origin="synthetic_demo",
            )
        )

    # 5. Tabla CN por defecto + atributos agronómicos demo en Querétaro
    ensure_default_cn_table(db)
    demo_parcel = db.scalar(select(Parcel).where(Parcel.name == parcel_name))
    if demo_parcel is not None:
        if db.scalar(select(SoilProperty).where(SoilProperty.parcel_id == demo_parcel.id)) is None:
            db.add(
                SoilProperty(
                    parcel_id=demo_parcel.id,
                    texture="franco_arcilloso",
                    hsg_group="C",
                    infiltration_rate_mm_h=3.5,
                    permeability_cm_h=0.5,
                    area_fraction=1.0,
                    notes="DATO SINTÉTICO/DEMO: Suelo franco-arcilloso típico del Bajío.",
                )
            )
        if db.scalar(select(LandCover).where(LandCover.parcel_id == demo_parcel.id)) is None:
            db.add(
                LandCover(
                    parcel_id=demo_parcel.id,
                    crop_type="Maíz grano",
                    surface_condition="vegetacion",
                    vegetation_cover_pct=75.0,
                    area_fraction=0.85,
                    resolved_cn=82,
                )
            )
            db.add(
                LandCover(
                    parcel_id=demo_parcel.id,
                    crop_type="Borde y brecha",
                    surface_condition="caminos",
                    vegetation_cover_pct=10.0,
                    area_fraction=0.15,
                    resolved_cn=87,
                )
            )
        if (
            db.scalar(
                select(AgriculturalPractice).where(AgriculturalPractice.parcel_id == demo_parcel.id)
            )
            is None
        ):
            db.add(
                AgriculturalPractice(
                    parcel_id=demo_parcel.id,
                    tillage_type="conservacion",
                    has_terraces=False,
                    contour_farming=True,
                    notes="DATO SINTÉTICO/DEMO: Labranza de conservación con surcos en contorno.",
                )
            )
        db.flush()
        compute_parcel_agronomy(db, demo_parcel)

    # 6. Estación meteorológica y eventos de lluvia sintéticos/demo
    station = db.scalar(select(WeatherStation).where(WeatherStation.code == "QRO-DEMO-01"))
    if station is None:
        station = WeatherStation(
            name="Estación Demo El Marqués (Sintética)",
            code="QRO-DEMO-01",
            geom_point=dict(mapping(Point(-100.3390, 20.6640))),
            lat=20.6640,
            lon=-100.3390,
            elevation_m=1894.0,
            data_origin="synthetic_demo",
        )
        db.add(station)
        db.flush()

        demo_storms = [
            (
                "Lluvia ligera de primavera (Demo)",
                18.0,
                90.0,
                datetime(2025, 6, 12, 16, 0, tzinfo=UTC),
            ),
            (
                "Tormenta moderada verano (Demo)",
                42.0,
                90.0,
                datetime(2025, 7, 19, 17, 30, tzinfo=UTC),
            ),
            (
                "Aguacero intenso agosto (Demo)",
                68.0,
                120.0,
                datetime(2025, 8, 8, 18, 0, tzinfo=UTC),
            ),
            (
                "Evento extremo septiembre (Demo)",
                95.0,
                120.0,
                datetime(2025, 9, 14, 19, 0, tzinfo=UTC),
            ),
            ("Lluvia otoñal moderada (Demo)", 31.0, 90.0, datetime(2025, 10, 4, 15, 0, tzinfo=UTC)),
            ("Tormenta verano 2026 (Demo)", 54.0, 90.0, datetime(2026, 7, 22, 17, 0, tzinfo=UTC)),
        ]
        for ev_name, depth, dur_min, start_dt in demo_storms:
            db.add(
                RainfallEvent(
                    station_id=station.id,
                    parcel_id=demo_parcel.id if demo_parcel else None,
                    name=ev_name,
                    total_depth_mm=depth,
                    intensity_mm_h=round(depth / (dur_min / 60.0), 2),
                    duration_min=dur_min,
                    start_time=start_dt,
                    end_time=start_dt + timedelta(minutes=dur_min),
                    distribution_type="scs_type_ii",
                    source_format="seed_demo",
                    data_origin="synthetic_demo",
                )
            )

    # 7. DEM sintético inicial + hidrología espacial (solo cuando se solicita en CLI/Docker)
    if create_demo_dem and demo_parcel is not None:
        demo_dem = db.scalar(select(DEM).where(DEM.parcel_id == demo_parcel.id))
        if demo_dem is None:
            demo_dem = create_interpolated_dem(
                db,
                parcel=demo_parcel,
                method="idw",
                resolution_m=6.0,
                idw_power=2.0,
                name="DEM Demo Querétaro (IDW 6 m · Sintético)",
            )
        if demo_dem.hydrology_stats is None:
            process_dem_hydrology(db, dem=demo_dem, preserve_depressions=False)

        # 8. Precargar los 3 escenarios estándar (Baja / Media / Alta) para demo inmediata
        has_sim = db.scalar(select(Simulation).where(Simulation.parcel_id == demo_parcel.id))
        if has_sim is None:
            analista = user_map.get(ROLE_ANALISTA)
            for sc in ("low", "medium", "high"):
                sim = run_hydrological_simulation(
                    db,
                    parcel=demo_parcel,
                    dem=demo_dem,
                    payload=SimulationCreate(
                        parcel_id=demo_parcel.id,
                        dem_id=demo_dem.id,
                        scenario_type=sc,  # type: ignore[arg-type]
                        agricultural_period="PV-2026",
                    ),
                    user_id=analista.id if analista else None,
                )
                load_or_evaluate_risk(db, sim)

    db.commit()


def main() -> None:
    with SessionLocal() as db:
        seed_database(db, create_demo_dem=True)
    print("Seed demo completado (roles, usuarios, parcelas y DEM sintético de Querétaro).")


if __name__ == "__main__":
    main()
