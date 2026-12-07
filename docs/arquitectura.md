# Arquitectura del Sistema — HidroAgro

## 1. Diagrama de Componentes y Flujo de Datos

```mermaid
flowchart LR
    subgraph Client["Frontend SPA (React 18 + TypeScript)"]
        UI["UI Técnica / Dashboards por Rol"]
        Map2D["Mapa 2D (MapLibre GL JS)"]
        View3D["Visor 3D (Three.js / R3F)"]
        Charts["Gráficas y Validación #N (ECharts)"]
    end

    subgraph API["Backend REST (FastAPI /api/v1)"]
        Sec["JWT + Argon2 + RBAC + Rate Limit + Security Headers"]
        Routers["Endpoints OpenAPI 3.1"]
        Services["Servicios: Importadores, DEM, Hidrología, Simulación, Riesgo, Reportes"]
    end

    subgraph Async["Cola Asíncrona"]
        Redis[("Redis 7")]
        Worker["RQ Worker (hydrology)"]
    end

    subgraph Engine["Motor Hidrológico Puro (hydrology-engine v1.0.0)"]
        CRS["crs.py (WGS84 <-> UTM)"]
        DEM["interpolation.py & terrain.py"]
        Flow["flow.py (Priority-Flood + D8)"]
        Sim["scs_cn.py, rational.py, routing.py"]
        Risk["risk.py (Inundación 5 clases + Erosión LS)"]
    end

    subgraph Persistence["Persistencia"]
        PG[("PostgreSQL 16 + PostGIS 3.4")]
        Storage[("Almacenamiento Local GeoTIFF / PNG / PDF / XLSX")]
    end

    UI --> Routers
    Map2D --> Routers
    View3D --> Routers
    Charts --> Routers

    Routers --> Sec --> Services
    Services --> PG
    Services --> Storage
    Services --> Engine
    Services -.-> Redis --> Worker --> Engine
```

---

## 2. Separación de Capas

1. **`hydrology-engine/` (Dominio científico puro):** cero dependencias web ni ORM; versionado semánticamente (`1.0.0`), testeado unitariamente contra soluciones analíticas y DEMs sintéticos.
2. **`backend/app/services/` (Lógica de aplicación):** orquesta el motor, persiste rasters GeoTIFF y overlays PNG, limpia artefactos en disco al eliminar parcelas/DEMs/simulaciones, registra auditoría y genera reportes PDF (con escape XML seguro en ReportLab) y Excel.
3. **`backend/app/api/v1/` (Capa de transporte):** contratos Pydantic v2 con validación estricta de unidades y rangos, control RBAC por dependencia (con protección contra auto-bloqueo del administrador) y rate limiting.
4. **`backend/app/db/` (Persistencia):** SQLAlchemy 2.0 + GeoAlchemy2 (PostGIS `GEOMETRY(..., 4326)` en PostgreSQL con tipo portable WKT en SQLite para tests rápidos) + migraciones Alembic `0001`–`0006`.
5. **`frontend/src/` (Presentación):** React 18 + TypeScript strict con code-splitting (`vendor-maplibre`, `vendor-three`, `vendor-echarts`), deduplicación de refrescos JWT concurrentes y reintento `401` en descargas binarias, liberación de geometrías WebGL, modo claro/oscuro y paletas accesibles para daltonismo.

---

## 3. Modelo de Datos (17 tablas)

| Tabla | Propósito |
|---|---|
| `roles` | Definición de los 5 roles y permisos JSON |
| `users` | Cuentas de usuario con hash Argon2 y FK a `roles` |
| `refresh_tokens` | Control de rotación y revocación de refresh tokens JWT |
| `parcels` | Polígono `GEOMETRY(POLYGON, 4326)`, área $\text{m}^2$/ha, `utm_epsg`, centroide, propietario y `data_origin` |
| `elevation_points` | Puntos `GEOMETRY(POINT, 4326)` con elevación m.s.n.m. y formato origen |
| `dems` | Metadatos del DEM (resolución, CRS, bbox WGS84, estadísticas, ruta GeoTIFF, malla 3D e hidrología D8) |
| `soil_properties` | Textura, HSG (A/B/C/D), infiltración, permeabilidad y fracción de área |
| `land_cover` | Cultivo, condición superficial, cobertura vegetal %, fracción y CN resuelto |
| `agricultural_practices` | Tipo de labranza, terrazas y surcos en contorno por parcela |
| `cn_lookup_table` | Tabla NRCS TR-55 configurable por el Administrador |
| `parcel_history` | Auditoría de cambios agronómicos (usuario, fecha, valor anterior y nuevo) |
| `weather_stations` | Estaciones meteorológicas con ubicación `GEOMETRY(POINT, 4326)` |
| `rainfall_events` | Eventos de lluvia (lámina mm, intensidad mm/h, duración min, inicio/fin, distribución) |
| `simulations` | Parámetros, resultados SCS-CN/Racional, hidrograma, sección transversal, advertencias, `validation_number` y `engine_version` |
| `simulation_results` | Rasters GeoTIFF y overlays PNG derivados (`runoff_volume`, `ponding_depth`, `flood_risk`, `erosion_index`) |
| `reports` | Historial de reportes PDF y Excel generados |
| `audit_log` | Bitácora global de accesos y mutaciones sensibles |

---

## 4. Matriz de Permisos (RBAC — RF-11)

| Acción | Admin | Técnico | Analista | Productor | Consulta |
|---|:-:|:-:|:-:|:-:|:-:|
| Gestionar usuarios / tabla CN / auditoría | ✔ | | | | |
| CRUD parcelas e importación topográfica | ✔ | ✔ | | | |
| Registrar suelo, cultivo, prácticas y lluvia | ✔ | ✔ | | | |
| Procesar DEM, D8, simular y evaluar riesgo | ✔ | | ✔ | | |
| Ver resultados/alertas de sus parcelas | ✔ | ✔ | ✔ | ✔ | |
| Ver mapas, comparar y exportar reportes | ✔ | ✔ | ✔ | ✔ | ✔ |
