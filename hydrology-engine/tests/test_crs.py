"""Pruebas unitarias para CRS, validación geográfica y cálculo de superficie UTM."""

import pytest
from hydrology_engine.crs import (
    CoordinateValidationError,
    compute_polygon_area_utm,
    epsg_from_lonlat,
    reproject_geometry,
    validate_coordinate,
)
from shapely.geometry import Polygon


def test_epsg_from_lonlat_queretaro() -> None:
    # Querétaro, México (~20.59° N, -100.39° W) -> UTM Zona 14N (EPSG:32614)
    assert epsg_from_lonlat(lon=-100.39, lat=20.59) == "EPSG:32614"


def test_epsg_from_lonlat_southern_hemisphere() -> None:
    # Buenos Aires (~-34.6° S, -58.4° W) -> UTM Zona 21S (EPSG:32721)
    assert epsg_from_lonlat(lon=-58.4, lat=-34.6) == "EPSG:32721"


def test_validate_coordinate_bounds() -> None:
    assert validate_coordinate(20.6, -100.4, 1850.0) == (20.6, -100.4, 1850.0)
    with pytest.raises(CoordinateValidationError):
        validate_coordinate(95.0, -100.4)
    with pytest.raises(CoordinateValidationError):
        validate_coordinate(20.6, -181.0)
    with pytest.raises(CoordinateValidationError):
        validate_coordinate(20.6, -100.4, 12000.0)


def test_compute_polygon_area_known_square_in_utm() -> None:
    # Construimos un cuadrado exacto de 200 m x 200 m (40,000 m² = 4.0 ha) en UTM 14N
    # y lo reproyectamos a WGS 84 para verificar precisión de ida y vuelta.
    square_utm = Polygon(
        [
            (355000.0, 2278000.0),
            (355200.0, 2278000.0),
            (355200.0, 2278200.0),
            (355000.0, 2278200.0),
            (355000.0, 2278000.0),
        ]
    )
    square_wgs84 = reproject_geometry(square_utm, src_epsg="EPSG:32614", dst_epsg="EPSG:4326")
    assert isinstance(square_wgs84, Polygon)

    result = compute_polygon_area_utm(square_wgs84)
    assert result.utm_epsg == "EPSG:32614"
    assert abs(result.area_m2 - 40_000.0) < 0.5
    assert abs(result.area_ha - 4.0) < 0.0005
