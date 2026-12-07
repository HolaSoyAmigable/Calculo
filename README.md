# HidroAgro — Plataforma Web GIS de Análisis de Escurrimiento Superficial Agrícola

**HidroAgro** es una plataforma web GIS e hidrológica de código abierto diseñada para el análisis del escurrimiento superficial del agua de lluvia en parcelas agrícolas. A partir de levantamientos topográficos (CSV, Excel, GeoJSON, Shapefile, KML) o Modelos Digitales de Elevación (DEM en GeoTIFF), reconstruye el relieve en **2D y 3D**, calcula pendientes y depresiones, traza redes de drenaje D8, simula infiltración y escurrimiento superficial (**SCS-CN**, **Método Racional**, **Hidrograma Unitario SCS** y **Manning**), clasifica zonas susceptibles a inundación y erosión hídrica, compara escenarios y exporta cartografía y reportes técnicos en **PDF y Excel**.

> **Motor hidrológico desacoplado:** `hydrology-engine` (`Motor de simulación v1.0.0`), paquete Python puro sin dependencias web ni ORM, validado contra casos de referencia calculados a mano (`error <= 1%`) y DEMs sintéticos con solución conocida.

---

## Tabla de contenido

1. [Funcionalidades principales (RF-01 a RF-11)](#funcionalidades-principales-rf-01-a-rf-11)
2. [Arquitectura y stack tecnológico](#arquitectura-y-stack-tecnológico)
3. [Estructura del repositorio](#estructura-del-repositorio)
4. [Guía de ejecución con Docker Compose (recomendada)](#guía-de-ejecución-con-docker-compose-recomendada)
5. [Ejecución y pruebas locales (sin Docker)](#ejecución-y-pruebas-locales-sin-docker)
6. [Variables de entorno](#variables-de-entorno)
7. [Usuarios demo y control de acceso (RBAC)](#usuarios-demo-y-control-de-acceso-rbac)
8. [Resumen de la metodología hidrológica](#resumen-de-la-metodología-hidrológica)
9. [Endpoints principales de la API REST](#endpoints-principales-de-la-api-rest)
10. [Datos sintéticos de demostración](#datos-sintéticos-de-demostración)
11. [Respaldos y restauración de base de datos](#respaldos-y-restauración-de-base-de-datos)
12. [Documentación técnica detallada](#documentación-técnica-detallada)
13. [Solución de problemas frecuentes](#solución-de-problemas-frecuentes)

---

## Funcionalidades principales (RF-01 a RF-11)

| Módulo | Código | Descripción |
|---|---|---|
| **Parcelas y geografía** | RF-01 | Dibujo interactivo en mapa 2D, importación de polígonos (GeoJSON, Shapefile `.zip`, KML), captura manual e importación masiva de puntos de elevación (CSV, XLSX, GeoJSON, SHP, KML) y cálculo automático de área en proyección UTM WGS 84. |
| **Terreno, DEM y relieve 3D** | RF-02 | Interpolación de DEM mediante **IDW**, **TIN** o **Kriging ordinario**, carga de GeoTIFF con reproyección automática a UTM, cálculo de pendientes (° y %) con Horn 3×3, detección de depresiones (Priority-Flood) y visor 3D interactivo en Three.js. |
| **Agronomía y Número de Curva (CN)** | RF-03 | Registro de suelos (textura y Grupo Hidrológico HSG A/B/C/D), cultivos/coberturas, prácticas de manejo (labranza, contorno, terrazas), tabla CN (NRCS TR-55) configurable y cálculo de CN compuesto ponderado con historial de cambios. |
| **Estaciones y precipitación** | RF-04 | Gestión de estaciones meteorológicas, registro manual e importación CSV/Excel de tormentas, validación de lámina/intensidad/duración y resúmenes agregados por día, mes o año. |
| **Hidrología espacial (D8)** | RF-05 | Preprocesamiento Priority-Flood (con opción de conservar depresiones reales), dirección de flujo D8, acumulación de flujo en `O(N)` (Kahn), extracción de cauce principal, rutas secundarias, convergencias, salidas y sección transversal. |
| **Simulación de escurrimiento** | RF-06 | Escenarios predefinidos (Baja, Media, Alta), periodo de retorno, evento histórico o personalizado; cálculo con **SCS-CN** (AMC I/II/III, `λ` configurable, ajuste opcional por pendiente), **Método Racional** (`tc` Kirpich / SCS Lag), **Hidrograma Unitario Triangular SCS**, enrutamiento espacial y tarjeta **Validación #N** con tirante estimado (Manning). |
| **Cartografía y exportación de mapas** | RF-07 | Mapa 2D (Satélite, Topográfico, OSM), superposición de capas raster con opacidad, leyenda, flecha de norte, escala gráfica y exportación cartográfica en **PNG** y **PDF**. |
| **Riesgo de inundación y erosión** | RF-08 | Clasificación discreta en 5 niveles (Muy baja a Muy alta) con paletas aptas para daltonismo, umbrales configurables, índice relativo de erosión (LS-RUSLE simplificado), detección de afectación a parcelas colindantes y alertas claras para el productor. |
| **Comparación de escenarios** | RF-09 | Ejecución en lote de escenarios estándar (Baja/Media/Alta), comparación tabular de volúmenes/picos/áreas de riesgo/deltas y superposición de hidrogramas con Apache ECharts. |
| **Reportes técnicos** | RF-10 | Generación y descarga de reportes técnicos en **PDF** (ReportLab con mapas y gráficas embebidas) y libros **Excel (.xlsx)** de hasta 8 hojas (`openpyxl`), incluyendo metadatos, origen de datos y nota de incertidumbre. |
| **Seguridad, RBAC y auditoría** | RF-11 | Autenticación JWT (Argon2 + rotación de refresh tokens + logout), 5 roles diferenciados, rate limiting, cabeceras HTTP de seguridad y bitácora de auditoría. |

---

## Arquitectura y stack tecnológico

- **Motor hidrológico (`/hydrology-engine`):** Python 3.11+, NumPy, SciPy, Shapely, PyProj, Rasterio.
- **Backend (`/backend`):** FastAPI (`/api/v1`), SQLAlchemy 2.0 + GeoAlchemy2, PostgreSQL 16 + PostGIS 3.4, Alembic, Redis 7 + RQ, ReportLab, Matplotlib, openpyxl, PyJWT, Argon2.
- **Frontend (`/frontend`):** React 18, TypeScript (modo estricto), Vite, Tailwind CSS, Zustand, MapLibre GL JS, Three.js (`@react-three/fiber` + `@react-three/drei`), Apache ECharts.
- **Infraestructura (`/infra`):** Docker Compose v2, Dockerfiles dedicados y scripts de respaldo/restauración para Windows PowerShell y Linux/macOS Bash.

---

## Estructura del repositorio

```text
Calculo/
├── hydrology-engine/     # Motor Python puro (CRS, IDW/TIN/Kriging, Horn, Priority-Flood, D8, SCS-CN, Racional, UH SCS, Riesgo)
│   ├── src/hydrology_engine/
│   └── tests/            # 29 pruebas unitarias y casos de referencia
├── backend/              # API FastAPI (/api/v1), modelos PostGIS, migraciones Alembic, servicios y worker RQ
│   ├── alembic/          # Migraciones 0001 a 0006
│   ├── app/
│   └── tests/            # 20 pruebas de integración y regresión
├── frontend/             # SPA React + TypeScript + MapLibre 2D + Three.js 3D + ECharts
│   └── src/
├── data/
│   ├── sample/           # Conjunto sintético/demo de Querétaro, México (GeoJSON, CSV, GeoTIFF)
│   └── storage/          # Almacenamiento local de rasters, mallas y reportes (ignorado por Git)
├── infra/
│   ├── docker/           # backend.Dockerfile y frontend.Dockerfile
│   ├── db/               # init.sql (extensión PostGIS)
│   └── backups/          # Scripts backup_db / restore_db (PowerShell y Bash)
├── docs/                 # Documentación técnica completa y especificación OpenAPI 3.1
├── docker-compose.yml
├── .env.example
└── pyproject.toml
```

---

## Guía de ejecución con Docker Compose (recomendada)

### Requisitos previos
- **Docker Desktop** (Windows/macOS) o **Docker Engine + Docker Compose v2** (Linux).
- Puertos libres en el equipo local: `5173` (frontend), `8000` (API), `5432` (PostgreSQL/PostGIS) y `6379` (Redis).

### Paso 1: Clonar el repositorio y configurar variables de entorno

En **Windows (PowerShell)**:
```powershell
git clone https://github.com/HolaSoyAmigable/Calculo.git
cd Calculo
Copy-Item .env.example .env
```

En **Linux / macOS**:
```bash
git clone https://github.com/HolaSoyAmigable/Calculo.git
cd Calculo
cp .env.example .env
```

### Paso 2: Construir y levantar los servicios

```bash
docker compose up --build -d
```

Al iniciar por primera vez, el contenedor `hidroagro_backend` ejecuta automáticamente:
1. Migraciones de base de datos (`alembic upgrade head`).
2. Carga idempotente de datos de demostración (`python -m app.seeds.seed_demo`): 5 roles, 5 usuarios demo, 2 parcelas colindantes en Querétaro, 49 puntos de elevación, DEM interpolado, hidrología D8, agronomía/CN, estación meteorológica, 6 eventos de lluvia y 3 simulaciones (Baja, Media y Alta).

### Paso 3: Verificar que todo esté activo

```bash
docker compose ps
```

| Servicio | URL | Descripción |
|---|---|---|
| **Aplicación Web (Frontend)** | http://localhost:5173 | Interfaz principal 2D/3D, simulador y reportes |
| **API Health Check** | http://localhost:8000/api/v1/health | Estado del servidor y versión del motor |
| **Swagger UI (OpenAPI)** | http://localhost:8000/api/v1/docs | Documentación interactiva de endpoints |
| **ReDoc** | http://localhost:8000/api/v1/redoc | Documentación de referencia OpenAPI |

### Detener los servicios

```bash
# Detener y eliminar contenedores (conserva los datos de PostgreSQL)
docker compose down

# Detener y borrar también los volúmenes de base de datos (reinicio limpio)
docker compose down -v
```

---

## Ejecución y pruebas locales (sin Docker)

Útil para desarrollo, depuración y ejecución de la suite de pruebas y calidad.

### Requisitos
- **Python 3.11+**
- **Node.js 20+** y `npm`

### Instalación y verificación (Windows PowerShell)

```powershell
# 1. Crear entorno virtual e instalar motor + backend en modo editable
python -m venv .venv
.venv\Scripts\pip.exe install -e ".\hydrology-engine[dev]" -e ".\backend[dev]"

# 2. Pruebas unitarias del motor hidrológico (29 pruebas)
.venv\Scripts\pytest.exe hydrology-engine/tests -v

# 3. Pruebas de integración y regresión de la API (20 pruebas en SQLite en memoria)
.venv\Scripts\pytest.exe backend/tests -v

# 4. Linter y verificación de tipos estricta (Python)
.venv\Scripts\ruff.exe check --config pyproject.toml hydrology-engine backend
.venv\Scripts\mypy.exe --config-file pyproject.toml hydrology-engine/src backend/app

# 5. Frontend: dependencias, verificación TypeScript, pruebas unitarias y build de producción
npm --prefix frontend install
npm --prefix frontend run typecheck
npm --prefix frontend test
npm --prefix frontend run build
```

En Linux/macOS sustituye `.venv\Scripts\` por `.venv/bin/`.

---

## Variables de entorno

El archivo `.env.example` documenta todas las variables soportadas por `backend`, `worker`, `db` y `frontend`. Docker Compose carga `.env.example` como base y aplica cualquier sobrescritura definida en `.env`:

| Variable | Valor por defecto (desarrollo) | Descripción |
|---|---|---|
| `POSTGRES_USER` | `hidroagro` | Usuario de PostgreSQL |
| `POSTGRES_PASSWORD` | `hidroagro_dev_password` | Contraseña de PostgreSQL |
| `POSTGRES_DB` | `hidroagro` | Nombre de la base de datos |
| `POSTGRES_PORT` | `5432` | Puerto expuesto de PostgreSQL |
| `JWT_SECRET_KEY` | *(cambiar en producción)* | Clave de firma HS256 (mínimo 32 caracteres) |
| `CORS_ORIGINS` | `http://localhost:5173,http://127.0.0.1:5173` | Orígenes permitidos para CORS |
| `VITE_API_URL` | `http://localhost:8000/api/v1` | URL base del backend consumida por el frontend |
| `MAX_UPLOAD_SIZE_MB` | `50` | Límite de tamaño para importaciones y GeoTIFF |

> **Importante:** Nunca subas tu archivo `.env` con credenciales reales a control de versiones (está excluido en `.gitignore`).

---

## Usuarios demo y control de acceso (RBAC)

La pantalla de inicio de sesión incluye accesos rápidos para probar los 5 perfiles definidos en RF-11:

| Rol | Correo | Contraseña | Capacidades principales |
|---|---|---|---|
| **Administrador** | `admin@hidroagro.demo` | `Admin123!` | Gestión de usuarios/roles, tabla CN configurable, bitácora de auditoría y control total |
| **Técnico agrícola** | `tecnico@hidroagro.demo` | `Tecnico123!` | Alta/edición de parcelas, puntos topográficos, suelos, cultivos, prácticas y lluvias |
| **Analista hidrológico** | `analista@hidroagro.demo` | `Analista123!` | Interpolación/carga de DEM, red D8, simulaciones SCS-CN/Racional, riesgo y exportación |
| **Productor agrícola** | `productor@hidroagro.demo` | `Productor123!` | Acceso restringido a sus propias parcelas, relieve 3D, alertas simplificadas y reportes |
| **Usuario de consulta** | `consulta@hidroagro.demo` | `Consulta123!` | Solo lectura en mapas 2D/3D, comparador de escenarios y descarga de reportes |

---

## Resumen de la metodología hidrológica

1. **Sistema de coordenadas:** Almacenamiento en **WGS 84 (`EPSG:4326`)** y reproyección automática a la zona **UTM WGS 84** correspondiente (`EPSG:326xx` / `EPSG:327xx`, en Querétaro `EPSG:32614`) para métricas exactas de área, pendientes, longitudes y volúmenes.
2. **Terreno y flujo:** Pendientes con gradiente **Horn 3×3**, llenado de depresiones con **Priority-Flood** (con preservación opcional de depresiones reales y avance estricto en `float32` mediante `np.nextafter` para evitar planicies falsas a cualquier altitud, incluyendo 1024–2048 m.s.n.m.) y acumulación de flujo **D8** mediante ordenamiento topológico de Kahn.
3. **Escurrimiento superficial (SCS-CN):**
   - Retención potencial máxima: `S = (25400 / CN) - 254` (mm)
   - Abstracción inicial: `Ia = λ · S` (`λ = 0.20` por defecto, configurable ej. `0.05`)
   - Escurrimiento directo: `Q = (P - Ia)^2 / (P - Ia + S)` si `P > Ia`, o `0` en caso contrario.
   - Ajuste por humedad antecedente **AMC I / II / III** (Chow et al., 1988) y ajuste opcional por pendiente (Sharpley & Williams, 1990).
4. **Caudal pico e hidrograma:** Método Racional (`Q = C · i · A / 360`) con tiempo de concentración **Kirpich** o **SCS Lag** (`t_L = 0.001362 · L^0.8 · (1000/CN - 9)^0.7 · Y^-0.5` con `L` en metros y `Y` en %; si el ajuste AMC lleva el `CN` fuera de `[30, 99]`, se acota al rango válido emitiendo una advertencia en lugar de fallar) e **Hidrograma Unitario Triangular SCS** con distribución SCS Tipo II, bloques alternos o uniforme.
5. **Hidráulica y riesgo:** Tirante y velocidad estimados en sección transversal mediante la ecuación de **Manning** (cuando el balance SCS-CN produce `Q = 0` sin override manual de `C`, el caudal efectivo enrutado es `0` y no se reporta tirante artificial en el cauce), susceptibilidad a inundación en 5 clases y erosión hídrica relativa mediante **LS-RUSLE simplificado**.

> Todos los resultados modelados se etiquetan explícitamente como **RESULTADO ESTIMADO** e incluyen la nota de incertidumbre y la versión del motor (`Motor de simulación v1.0.0`).

---

## Endpoints principales de la API REST

Todos los endpoints viven bajo el prefijo `/api/v1` (especificación completa en [`docs/openapi.json`](docs/openapi.json)):

- **Autenticación y administración:** `POST /auth/login`, `POST /auth/refresh`, `POST /auth/logout`, `GET /auth/me`, `GET/POST/PATCH /users`, `GET /audit-log`, `GET /health`
- **Parcelas y topografía:** `GET/POST/PATCH/DELETE /parcels`, `POST /parcels/import-polygon`, `GET/POST/DELETE /parcels/{id}/points`, `POST /parcels/{id}/points/import`
- **DEM y flujo D8:** `GET /parcels/{id}/dems`, `POST /parcels/{id}/dems/interpolate`, `POST /parcels/{id}/dems/upload`, `GET /dems/{id}/mesh`, `GET /dems/{id}/overlay/{layer}.png`, `POST/GET /dems/{id}/hydrology/process`
- **Agronomía y lluvias:** `GET /parcels/{id}/agronomy`, `POST/DELETE /parcels/{id}/soil`, `POST/DELETE /parcels/{id}/land-cover`, `PUT /parcels/{id}/practices`, `GET/PATCH /cn-table`, `GET/POST /weather-stations`, `GET/POST/DELETE /rainfall-events`, `POST /rainfall-events/import`, `GET /rainfall-events/summary`
- **Simulación, riesgo y reportes:** `GET/POST/DELETE /simulations`, `POST /simulations/run-standard-scenarios`, `POST /simulations/compare`, `GET /simulations/{id}/validation-card`, `GET/POST /simulations/{id}/risk`, `GET /simulations/{id}/neighbor-impacts`, `GET /simulations/{id}/export-map`, `GET/POST /reports/export`, `GET /reports/{id}/download`

---

## Datos sintéticos de demostración

Todos los archivos en `data/sample/` son **datos sintéticos generados exclusivamente para demostración académica** (etiquetados como `synthetic_demo`):
- `data/sample/queretaro_parcela_demo.geojson` — Parcela principal (~18 ha, El Marqués, Querétaro).
- `data/sample/queretaro_vecina_demo.geojson` — Parcela colindante sur aguas abajo (para pruebas de afectación vecinal).
- `data/sample/queretaro_puntos_elevacion_demo.csv` — Puntos topográficos lat/lon/elevación (`m.s.n.m.`).
- `data/sample/queretaro_dem_sintetico.tif` — GeoTIFF sintético en `EPSG:32614` (UTM Zona 14N).
- `data/sample/queretaro_lluvias_demo.csv` — Serie sintética de tormentas de ejemplo.

---

## Respaldos y restauración de base de datos

Se incluyen scripts automatizados para PostgreSQL/PostGIS dentro de `infra/backups/`:

```powershell
# Windows (PowerShell)
.\infra\backups\backup_db.ps1 -BackupDir .\backups -RetentionDays 7
.\infra\backups\restore_db.ps1 -BackupPath .\backups\hidroagro_backup_YYYYMMDD_HHMMSS.zip
```

```bash
# Linux / macOS
./infra/backups/backup_db.sh
```

Consulta el procedimiento completo y la estrategia de retención en [`docs/respaldos.md`](docs/respaldos.md).

---

## Documentación técnica detallada

- [**Metodología hidrológica, ecuaciones y supuestos**](docs/metodologia.md)
- [**Arquitectura del sistema, diagrama ER, CRS y RBAC**](docs/arquitectura.md)
- [**Guía de respaldos y restauración (PostgreSQL/PostGIS)**](docs/respaldos.md)
- [**Guion paso a paso de demostración**](docs/demo.md)
- [**Especificación OpenAPI 3.1 (50 rutas)**](docs/openapi.json)

---

## Solución de problemas frecuentes

- **Error `NetworkError when attempting to fetch resource` al iniciar sesión:** Verifica que el contenedor `hidroagro_backend` esté activo (`docker compose ps`) y responde en http://localhost:8000/api/v1/health. Revisa logs con `docker compose logs backend --tail 50`.
- **Docker Desktop no conectado en Windows (`npipe:////./pipe/dockerDesktopLinuxEngine`):** Abre Docker Desktop y espera a que el motor Linux aparezca como *Running* antes de ejecutar `docker compose up -d`.
- **Cambios en `.env` no se reflejan:** Recrea los contenedores afectados con `docker compose up -d --force-recreate backend worker`.
