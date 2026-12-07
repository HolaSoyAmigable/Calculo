# Guion de Demostración Académica (5–8 minutos)

Este recorrido demuestra de extremo a extremo los **11 criterios de aceptación** usando los datos **sintéticos/demo de Querétaro, México**.

## Paso 1 — Arranque y Autenticación RBAC (1 min)
1. Copiar `.env.example` a `.env`, ejecutar `docker compose up --build -d` y abrir http://localhost:5173.
2. Iniciar sesión como **Administrador** (`admin@hidroagro.demo` / `Admin123!`) usando el acceso rápido.
3. Mostrar brevemente la pestaña **Administración**: 5 roles RBAC, tabla editable **CN (NRCS TR-55)** y bitácora de auditoría.

## Paso 2 — Gestión de Parcelas e Importación (1 min)
1. En **Espacio de análisis**, seleccionar *Parcela Demo Querétaro — El Marqués (Sintética)* y mostrar la insignia **Demo sintético**, superficie calculada automáticamente en **UTM Zona 14N (`EPSG:32614`)** ($\text{ha}$ y $\text{m}^2$) y los 49 puntos topográficos en el mapa satelital/topográfico.
2. Demostrar el botón **Dibujar parcela** (dibujar un polígono nuevo sobre el mapa y ver el cálculo automático de superficie) o importar `data/sample/queretaro_puntos_elevacion_demo.csv`.

## Paso 3 — Terreno 3D y Hidrología Espacial D8 (1.5 min)
1. Abrir la pestaña derecha **Terreno** y revisar el DEM IDW (o subir `data/sample/queretaro_dem_sintetico.tif`).
2. Alternar en la barra superior a **Terreno 3D**: rotar/inclinar el relieve, ajustar el slider de **Exageración Z**, cambiar capas (*Elevación*, *Pendiente % / °*, *Depresiones*) y mostrar los marcadores 3D de punto máximo/mínimo y las **rutas de escurrimiento D8 en verde**.
3. Mostrar en 2D las capas *Dirección de flujo (D8)*, *Acumulación* y el popup de un **Punto de concentración**.

## Paso 4 — Suelo, CN Compuesto y Precipitación (1 min)
1. Abrir pestaña **Suelo**: mostrar textura franco-arcilloso (HSG C), coberturas (85 % maíz + 15 % caminos) y el **CN compuesto**. Activar **Terrazas**, guardar y verificar que el CN baja y se registra en el **Historial de cambios** (quién, cuándo, anterior → nuevo).
2. Abrir pestaña **Lluvia**: mostrar la estación demo, la serie histórica alternable por **Día / Mes / Año** y la importación de `data/sample/queretaro_lluvias_demo.csv`.

## Paso 5 — Simulación, Validación #N y Riesgo (1.5 min)
1. Abrir pestaña **Simular**: mostrar las simulaciones precargadas (*Baja*, *Media*, *Alta*) y abrir **Ver Validación #3**:
   - Sección transversal del cauce con tirante estimado (Manning).
   - Métricas SCS-CN ($P, I_a, F_a, Q$ en mm y $\text{m}^3$) y Método Racional ($Q_p, t_c$).
   - Hietograma + Hidrograma SCS.
   - Insignia **Resultado estimado**, nota de incertidumbre y pie **`Motor de simulación v1.0.0`**.
2. Abrir pestaña **Riesgo**: mostrar la clasificación en **5 niveles configurables** (ha y % sumando 100 %) de inundación y del índice relativo de erosión (LS), la detección de **Parcela Vecina Sur** afectada y descargar el **Mapa PNG/PDF** cartográfico.

## Paso 6 — Comparación de 3 Escenarios, Reportes y Vista Productor (1 min)
1. Ir a **Comparar y Reportes**: mostrar la comparación de los 3 escenarios (*Baja / Media / Alta*) con gráfica Precipitación vs. Escurrimiento, hidrogramas superpuestos y tabla comparativa ($\Delta\%$).
2. Exportar un **Reporte Técnico Completo en PDF** y un **Libro Excel (`.xlsx`)**.
3. Cerrar sesión e iniciar como **Productor** (`productor@hidroagro.demo` / `Productor123!`): comprobar que solo visualiza su parcela asignada con el panel de **Alertas para el Productor** en lenguaje claro y sin botones de edición/administración.
