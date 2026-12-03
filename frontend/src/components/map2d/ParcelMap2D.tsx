import { useEffect, useMemo, useRef, useState } from "react";
import maplibregl from "maplibre-gl";
import "maplibre-gl/dist/maplibre-gl.css";
import { Compass, Layers, Pentagon, RotateCcw, Save, X } from "lucide-react";
import type {
  DEMInfo,
  ElevationPoint,
  GeoJSONPolygon,
  HydrologyNetwork,
  Parcel,
  RiskSummary,
  SimOverlayLayer,
  TerrainLayerType,
} from "../../types/api";

export type BasemapId = "satellite" | "topo" | "osm";

function escapeHtml(raw: string): string {
  return raw
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;")
    .replaceAll("'", "&#39;");
}

interface ParcelMap2DProps {
  parcels: Parcel[];
  selectedParcelId: string | null;
  points: ElevationPoint[];
  activeDem?: DEMInfo | null;
  activeLayer?: TerrainLayerType;
  simOverlayLayer?: SimOverlayLayer;
  riskSummary?: RiskSummary | null;
  overlayUrl?: string | null;
  overlayOpacity?: number;
  hydrology?: HydrologyNetwork | null;
  showFlowRoutes?: boolean;
  canDraw: boolean;
  engineLabel: string;
  onSelectParcel: (parcelId: string) => void;
  onPolygonCreated: (polygon: GeoJSONPolygon) => void;
}

const BASEMAPS: Record<
  BasemapId,
  { label: string; tiles: string[]; attribution: string; maxzoom: number }
> = {
  satellite: {
    label: "Satélite",
    tiles: [
      "https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}",
    ],
    attribution: "Imágenes © Esri World Imagery",
    maxzoom: 19,
  },
  topo: {
    label: "Topográfico",
    tiles: ["https://tile.opentopomap.org/{z}/{x}/{y}.png"],
    attribution: "© OpenTopoMap (CC-BY-SA)",
    maxzoom: 17,
  },
  osm: {
    label: "Mapa base",
    tiles: ["https://tile.openstreetmap.org/{z}/{x}/{y}.png"],
    attribution: "© Colaboradores de OpenStreetMap",
    maxzoom: 19,
  },
};

function buildMapStyle(basemap: BasemapId): maplibregl.StyleSpecification {
  const bm = BASEMAPS[basemap];
  return {
    version: 8,
    sources: {
      basemap: {
        type: "raster",
        tiles: bm.tiles,
        tileSize: 256,
        attribution: bm.attribution,
        maxzoom: bm.maxzoom,
      },
    },
    layers: [
      {
        id: "basemap-layer",
        type: "raster",
        source: "basemap",
      },
    ],
  };
}

export function ParcelMap2D({
  parcels,
  selectedParcelId,
  points,
  activeDem = null,
  activeLayer = "none",
  simOverlayLayer = "none",
  riskSummary = null,
  overlayUrl = null,
  overlayOpacity = 0.78,
  hydrology = null,
  showFlowRoutes = true,
  canDraw,
  engineLabel,
  onSelectParcel,
  onPolygonCreated,
}: ParcelMap2DProps) {
  const containerRef = useRef<HTMLDivElement | null>(null);
  const mapRef = useRef<maplibregl.Map | null>(null);
  const [mapReady, setMapReady] = useState(false);
  const [basemap, setBasemap] = useState<BasemapId>("satellite");
  const [cursorCoords, setCursorCoords] = useState<{ lat: number; lon: number } | null>(null);
  const [isDrawing, setIsDrawing] = useState(false);
  const [draftVertices, setDraftVertices] = useState<Array<[number, number]>>([]);
  const [showPoints, setShowPoints] = useState(true);

  const isDrawingRef = useRef(isDrawing);
  isDrawingRef.current = isDrawing;

  const elevRange = useMemo(() => {
    if (points.length === 0) return { min: 1880, max: 1910 };
    let min = Infinity;
    let max = -Infinity;
    for (const pt of points) {
      if (pt.elevation_m < min) min = pt.elevation_m;
      if (pt.elevation_m > max) max = pt.elevation_m;
    }
    if (min === max) return { min: min - 1, max: max + 1 };
    return { min, max };
  }, [points]);

  // Inicializar mapa MapLibre GL
  useEffect(() => {
    if (!containerRef.current || mapRef.current) return;

    const map = new maplibregl.Map({
      container: containerRef.current,
      style: buildMapStyle("satellite"),
      center: [-100.3398, 20.6638], // Querétaro, México (zona demo)
      zoom: 15,
      attributionControl: {},
    });

    map.addControl(new maplibregl.NavigationControl({ showCompass: true }), "top-right");
    map.addControl(new maplibregl.ScaleControl({ maxWidth: 140, unit: "metric" }), "bottom-left");

    map.on("load", () => setMapReady(true));
    map.on("mousemove", (e) => {
      setCursorCoords({ lat: e.lngLat.lat, lon: e.lngLat.lng });
    });
    map.on("click", (e) => {
      if (isDrawingRef.current) {
        setDraftVertices((prev) => [...prev, [e.lngLat.lng, e.lngLat.lat]]);
        return;
      }

      if (map.getLayer("hydrology-outlets-pts")) {
        const outletFeats = map.queryRenderedFeatures(e.point, {
          layers: ["hydrology-outlets-pts"],
        });
        const feat = outletFeats[0];
        if (feat && feat.geometry.type === "Point") {
          const props = feat.properties as Record<string, string | number | boolean>;
          const coords = feat.geometry.coordinates as [number, number];
          new maplibregl.Popup({ offset: 10 })
            .setLngLat(coords)
            .setHTML(
              `<div style="font-size:12px;color:#0f172a;">
                <strong>Punto de concentración${props.is_primary ? " (Principal)" : ""}</strong><br/>
                Área drenante: ${Number(props.drainage_area_ha).toFixed(3)} ha<br/>
                Acumulación: ${Number(props.accumulation_cells)} celdas<br/>
                Elevación: ${Number(props.elevation_m).toFixed(2)} m.s.n.m.<br/>
                <em>Resultado estimado</em>
              </div>`,
            )
            .addTo(map);
          return;
        }
      }

      if (map.getLayer("points-circle")) {
        const ptFeats = map.queryRenderedFeatures(e.point, {
          layers: ["points-circle"],
        });
        const feat = ptFeats[0];
        if (feat && feat.geometry.type === "Point") {
          const props = feat.properties as Record<string, string | number>;
          const coords = feat.geometry.coordinates as [number, number];
          new maplibregl.Popup({ offset: 10 })
            .setLngLat(coords)
            .setHTML(
              `<div style="font-size:12px;color:#0f172a;">
                <strong>Elevación: ${Number(props.elevation_m).toFixed(2)} m.s.n.m.</strong><br/>
                Lat: ${Number(props.lat).toFixed(6)}<br/>
                Lon: ${Number(props.lon).toFixed(6)}<br/>
                Origen: ${escapeHtml(String(props.source_format ?? ""))}
              </div>`,
            )
            .addTo(map);
          return;
        }
      }

      if (map.getLayer("parcels-fill")) {
        const features = map.queryRenderedFeatures(e.point, {
          layers: ["parcels-fill"],
        });
        const clickedId = features[0]?.properties?.id as string | undefined;
        if (clickedId) {
          onSelectParcel(clickedId);
        }
      }
    });

    mapRef.current = map;
    return () => {
      map.remove();
      mapRef.current = null;
      setMapReady(false);
    };
  }, [onSelectParcel]);

  // Cambiar mapa base manteniendo fuentes y capas
  useEffect(() => {
    const map = mapRef.current;
    if (!map) return;
    setMapReady(false);
    map.setStyle(buildMapStyle(basemap));
    map.once("style.load", () => setMapReady(true));
  }, [basemap]);

  // Sincronizar capas GeoJSON de parcelas, puntos y borrador de dibujo
  useEffect(() => {
    const map = mapRef.current;
    if (!map || !mapReady) return;

    const parcelsGeoJSON: GeoJSON.FeatureCollection = {
      type: "FeatureCollection",
      features: parcels.map((p) => ({
        type: "Feature",
        properties: {
          id: p.id,
          name: p.name,
          area_ha: p.area_ha,
          selected: p.id === selectedParcelId ? 1 : 0,
        },
        geometry: p.geom_polygon,
      })),
    };

    const pointsGeoJSON: GeoJSON.FeatureCollection = {
      type: "FeatureCollection",
      features: showPoints
        ? points.map((pt) => ({
            type: "Feature",
            properties: {
              id: pt.id,
              elevation_m: pt.elevation_m,
              lat: pt.lat,
              lon: pt.lon,
              source_format: pt.source_format,
            },
            geometry: {
              type: "Point",
              coordinates: [pt.lon, pt.lat],
            },
          }))
        : [],
    };

    const draftFeatures: GeoJSON.Feature[] = [];
    if (draftVertices.length >= 3) {
      draftFeatures.push({
        type: "Feature",
        properties: {},
        geometry: {
          type: "Polygon",
          coordinates: [[...draftVertices, draftVertices[0]]],
        },
      });
    } else if (draftVertices.length === 2) {
      draftFeatures.push({
        type: "Feature",
        properties: {},
        geometry: {
          type: "LineString",
          coordinates: draftVertices,
        },
      });
    }
    for (const v of draftVertices) {
      draftFeatures.push({
        type: "Feature",
        properties: {},
        geometry: { type: "Point", coordinates: v },
      });
    }
    const draftGeoJSON: GeoJSON.FeatureCollection = {
      type: "FeatureCollection",
      features: draftFeatures,
    };

    const upsertSource = (id: string, data: GeoJSON.FeatureCollection) => {
      const existing = map.getSource(id) as maplibregl.GeoJSONSource | undefined;
      if (existing) {
        existing.setData(data);
      } else {
        map.addSource(id, { type: "geojson", data });
      }
    };

    upsertSource("parcels", parcelsGeoJSON);
    upsertSource("elevation-points", pointsGeoJSON);
    upsertSource("draft-polygon", draftGeoJSON);

    if (!map.getLayer("parcels-fill")) {
      map.addLayer({
        id: "parcels-fill",
        type: "fill",
        source: "parcels",
        paint: {
          "fill-color": [
            "case",
            ["==", ["get", "selected"], 1],
            "#0ea5e9",
            "#14b8a6",
          ],
          "fill-opacity": [
            "case",
            ["==", ["get", "selected"], 1],
            0.28,
            0.14,
          ],
        },
      });
    }

    if (!map.getLayer("parcels-outline")) {
      map.addLayer({
        id: "parcels-outline",
        type: "line",
        source: "parcels",
        paint: {
          "line-color": [
            "case",
            ["==", ["get", "selected"], 1],
            "#facc15",
            "#5eead4",
          ],
          "line-width": [
            "case",
            ["==", ["get", "selected"], 1],
            3,
            1.8,
          ],
        },
      });
    }

    if (!map.getLayer("points-circle")) {
      map.addLayer({
        id: "points-circle",
        type: "circle",
        source: "elevation-points",
        paint: {
          "circle-radius": 5,
          "circle-stroke-width": 1.2,
          "circle-stroke-color": "#0f172a",
          // Rampa accesible tipo Viridis (daltonismo-safe)
          "circle-color": [
            "interpolate",
            ["linear"],
            ["get", "elevation_m"],
            elevRange.min,
            "#440154",
            elevRange.min + (elevRange.max - elevRange.min) * 0.35,
            "#31688e",
            elevRange.min + (elevRange.max - elevRange.min) * 0.7,
            "#35b779",
            elevRange.max,
            "#fde725",
          ],
        },
      });
    } else {
      map.setPaintProperty("points-circle", "circle-color", [
        "interpolate",
        ["linear"],
        ["get", "elevation_m"],
        elevRange.min,
        "#440154",
        elevRange.min + (elevRange.max - elevRange.min) * 0.35,
        "#31688e",
        elevRange.min + (elevRange.max - elevRange.min) * 0.7,
        "#35b779",
        elevRange.max,
        "#fde725",
      ]);
    }

    if (!map.getLayer("draft-fill")) {
      map.addLayer({
        id: "draft-fill",
        type: "fill",
        source: "draft-polygon",
        filter: ["==", "$type", "Polygon"],
        paint: {
          "fill-color": "#f97316",
          "fill-opacity": 0.25,
        },
      });
      map.addLayer({
        id: "draft-line",
        type: "line",
        source: "draft-polygon",
        paint: {
          "line-color": "#f97316",
          "line-width": 2.5,
          "line-dasharray": [2, 2],
        },
      });
      map.addLayer({
        id: "draft-vertices",
        type: "circle",
        source: "draft-polygon",
        filter: ["==", "$type", "Point"],
        paint: {
          "circle-radius": 5,
          "circle-color": "#ffffff",
          "circle-stroke-color": "#ea580c",
          "circle-stroke-width": 2,
        },
      });
    }
  }, [mapReady, parcels, selectedParcelId, points, showPoints, draftVertices, elevRange]);

  // Superponer capa raster DEM (elevación, pendiente °/%, depresiones) + extremos min/max
  useEffect(() => {
    const map = mapRef.current;
    if (!map || !mapReady) return;

    const layerId = "dem-overlay-layer";
    const sourceId = "dem-overlay-source";

    if (map.getLayer(layerId)) map.removeLayer(layerId);
    if (map.getSource(sourceId)) map.removeSource(sourceId);

    if (activeDem && overlayUrl && (simOverlayLayer !== "none" || activeLayer !== "none")) {
      const [west, south, east, north] = activeDem.bbox_wgs84;
      map.addSource(sourceId, {
        type: "image",
        url: overlayUrl,
        coordinates: [
          [west, north],
          [east, north],
          [east, south],
          [west, south],
        ],
      });
      const beforeId = map.getLayer("parcels-outline") ? "parcels-outline" : undefined;
      map.addLayer(
        {
          id: layerId,
          type: "raster",
          source: sourceId,
          paint: {
            "raster-opacity": overlayOpacity,
            "raster-resampling": "nearest",
          },
        },
        beforeId,
      );
    }

    // Marcadores de punto más alto y más bajo del DEM
    const extremaFeatures: GeoJSON.Feature[] = activeDem
      ? [
          {
            type: "Feature",
            properties: {
              kind: "max",
              label: `Máx ${activeDem.stats_json.elevation_max_m.toFixed(1)} m`,
            },
            geometry: {
              type: "Point",
              coordinates: [
                activeDem.stats_json.max_point.lon,
                activeDem.stats_json.max_point.lat,
              ],
            },
          },
          {
            type: "Feature",
            properties: {
              kind: "min",
              label: `Mín ${activeDem.stats_json.elevation_min_m.toFixed(1)} m`,
            },
            geometry: {
              type: "Point",
              coordinates: [
                activeDem.stats_json.min_point.lon,
                activeDem.stats_json.min_point.lat,
              ],
            },
          },
        ]
      : [];

    const extremaData: GeoJSON.FeatureCollection = {
      type: "FeatureCollection",
      features: extremaFeatures,
    };
    const existingExtrema = map.getSource("dem-extrema") as maplibregl.GeoJSONSource | undefined;
    if (existingExtrema) {
      existingExtrema.setData(extremaData);
    } else {
      map.addSource("dem-extrema", { type: "geojson", data: extremaData });
    }
    if (!map.getLayer("dem-extrema-circles")) {
      map.addLayer({
        id: "dem-extrema-circles",
        type: "circle",
        source: "dem-extrema",
        paint: {
          "circle-radius": 7,
          "circle-stroke-width": 2,
          "circle-stroke-color": "#ffffff",
          "circle-color": [
            "case",
            ["==", ["get", "kind"], "max"],
            "#f59e0b",
            "#0284c7",
          ],
        },
      });
    }
  }, [mapReady, activeDem, activeLayer, simOverlayLayer, overlayUrl, overlayOpacity]);

  // Superponer rutas de escurrimiento, convergencias y puntos de concentración (RF-05)
  useEffect(() => {
    const map = mapRef.current;
    if (!map || !mapReady) return;

    const emptyFc: GeoJSON.FeatureCollection = { type: "FeatureCollection", features: [] };
    const streamsData = hydrology && showFlowRoutes ? hydrology.streams_geojson : emptyFc;
    const convData = hydrology && showFlowRoutes ? hydrology.convergences_geojson : emptyFc;
    const outletsData = hydrology && showFlowRoutes ? hydrology.outlets_geojson : emptyFc;

    const upsert = (id: string, data: GeoJSON.FeatureCollection) => {
      const src = map.getSource(id) as maplibregl.GeoJSONSource | undefined;
      if (src) src.setData(data);
      else map.addSource(id, { type: "geojson", data });
    };

    upsert("hydrology-streams", streamsData);
    upsert("hydrology-convergences", convData);
    upsert("hydrology-outlets", outletsData);

    if (!map.getLayer("hydrology-streams-line")) {
      map.addLayer({
        id: "hydrology-streams-line",
        type: "line",
        source: "hydrology-streams",
        layout: { "line-cap": "round", "line-join": "round" },
        paint: {
          "line-color": [
            "case",
            ["==", ["get", "is_main_channel"], true],
            "#22c55e",
            "#38bdf8",
          ],
          "line-width": [
            "case",
            ["==", ["get", "is_main_channel"], true],
            4,
            2.2,
          ],
          "line-opacity": 0.95,
        },
      });
    }

    if (!map.getLayer("hydrology-convergences-pts")) {
      map.addLayer({
        id: "hydrology-convergences-pts",
        type: "circle",
        source: "hydrology-convergences",
        paint: {
          "circle-radius": 5,
          "circle-color": "#c026d3",
          "circle-stroke-color": "#ffffff",
          "circle-stroke-width": 1.5,
        },
      });
    }

    if (!map.getLayer("hydrology-outlets-pts")) {
      map.addLayer({
        id: "hydrology-outlets-pts",
        type: "circle",
        source: "hydrology-outlets",
        paint: {
          "circle-radius": [
            "case",
            ["==", ["get", "is_primary"], true],
            8,
            5.5,
          ],
          "circle-color": "#f97316",
          "circle-stroke-color": "#ffffff",
          "circle-stroke-width": 2,
        },
      });
    }
  }, [mapReady, hydrology, showFlowRoutes]);

  // Enfocar parcela seleccionada
  useEffect(() => {
    const map = mapRef.current;
    if (!map || !selectedParcelId) return;
    const selected = parcels.find((p) => p.id === selectedParcelId);
    if (!selected) return;
    const ring = selected.geom_polygon.coordinates[0];
    if (!ring || ring.length === 0) return;
    const bounds = new maplibregl.LngLatBounds();
    for (const coord of ring) {
      bounds.extend([coord[0], coord[1]]);
    }
    map.fitBounds(bounds, { padding: 70, maxZoom: 16.5, duration: 600 });
  }, [selectedParcelId, parcels]);

  const handleFinishDraw = () => {
    if (draftVertices.length < 3) return;
    const closedRing = [...draftVertices, draftVertices[0]];
    onPolygonCreated({
      type: "Polygon",
      coordinates: [closedRing],
    });
    setDraftVertices([]);
    setIsDrawing(false);
  };

  const handleCancelDraw = () => {
    setDraftVertices([]);
    setIsDrawing(false);
  };

  return (
    <div className="relative h-full w-full overflow-hidden rounded-lg border border-slate-200 dark:border-slate-800">
      <div
        ref={containerRef}
        className={`h-full w-full ${isDrawing ? "cursor-crosshair" : ""}`}
      />

      {/* Barra superior izquierda: selector de mapa base y herramientas de dibujo */}
      <div className="absolute left-3 top-3 z-10 flex flex-wrap items-center gap-2">
        <div className="flex items-center rounded-lg border border-slate-200 bg-white/95 p-1 shadow-sm backdrop-blur dark:border-slate-700 dark:bg-slate-900/95">
          <Layers className="mx-1.5 h-4 w-4 text-slate-500" />
          {(Object.keys(BASEMAPS) as BasemapId[]).map((id) => (
            <button
              key={id}
              type="button"
              onClick={() => setBasemap(id)}
              className={`rounded-md px-2.5 py-1 text-xs font-medium transition ${
                basemap === id
                  ? "bg-brand-600 text-white shadow-sm"
                  : "text-slate-700 hover:bg-slate-100 dark:text-slate-300 dark:hover:bg-slate-800"
              }`}
            >
              {BASEMAPS[id].label}
            </button>
          ))}
        </div>

        <button
          type="button"
          onClick={() => setShowPoints((s) => !s)}
          className={`rounded-lg border px-2.5 py-1.5 text-xs font-medium shadow-sm backdrop-blur transition ${
            showPoints
              ? "border-brand-600 bg-brand-600 text-white"
              : "border-slate-200 bg-white/95 text-slate-700 dark:border-slate-700 dark:bg-slate-900/95 dark:text-slate-200"
          }`}
        >
          Puntos ({points.length})
        </button>

        {canDraw && !isDrawing && (
          <button
            type="button"
            onClick={() => {
              setDraftVertices([]);
              setIsDrawing(true);
            }}
            className="inline-flex items-center gap-1.5 rounded-lg border border-orange-500 bg-orange-500 px-3 py-1.5 text-xs font-semibold text-white shadow-sm hover:bg-orange-600"
          >
            <Pentagon className="h-3.5 w-3.5" />
            Dibujar parcela
          </button>
        )}

        {isDrawing && (
          <div className="flex items-center gap-1.5 rounded-lg border border-orange-400 bg-white/95 px-2.5 py-1 text-xs shadow-md dark:bg-slate-900/95">
            <span className="font-medium text-orange-700 dark:text-orange-300">
              Clic en el mapa ({draftVertices.length} vértices)
            </span>
            <button
              type="button"
              onClick={() => setDraftVertices((v) => v.slice(0, -1))}
              disabled={draftVertices.length === 0}
              className="rounded p-1 text-slate-600 hover:bg-slate-100 disabled:opacity-40 dark:text-slate-300 dark:hover:bg-slate-800"
              title="Deshacer último vértice"
            >
              <RotateCcw className="h-3.5 w-3.5" />
            </button>
            <button
              type="button"
              onClick={handleFinishDraw}
              disabled={draftVertices.length < 3}
              className="inline-flex items-center gap-1 rounded bg-emerald-600 px-2 py-1 font-semibold text-white hover:bg-emerald-700 disabled:opacity-40"
            >
              <Save className="h-3.5 w-3.5" />
              Cerrar y guardar
            </button>
            <button
              type="button"
              onClick={handleCancelDraw}
              className="rounded p-1 text-slate-500 hover:bg-slate-100 dark:hover:bg-slate-800"
              title="Cancelar dibujo"
            >
              <X className="h-3.5 w-3.5" />
            </button>
          </div>
        )}
      </div>

      {/* Flecha de Norte cartográfica */}
      <div className="pointer-events-none absolute right-3 top-28 z-10 flex flex-col items-center rounded-lg border border-slate-200/80 bg-white/90 px-2 py-1.5 shadow-sm dark:border-slate-700 dark:bg-slate-900/90">
        <span className="text-[10px] font-bold tracking-wider text-slate-800 dark:text-slate-100">
          N
        </span>
        <Compass className="h-4 w-4 text-brand-600 dark:text-teal-400" />
      </div>

      {/* Leyenda siempre visible + pie con versión del motor */}
      <div className="absolute bottom-8 right-3 z-10 w-56 rounded-lg border border-slate-200/90 bg-white/95 p-2.5 text-xs shadow-md backdrop-blur dark:border-slate-700 dark:bg-slate-900/95">
        <div className="mb-1.5 font-semibold text-slate-800 dark:text-slate-100">Leyenda</div>
        <div className="space-y-1 text-[11px] text-slate-600 dark:text-slate-300">
          <div className="flex items-center gap-2">
            <span className="inline-block h-3 w-4 rounded-sm border-2 border-yellow-400 bg-sky-500/30" />
            <span>Parcela seleccionada</span>
          </div>
          <div className="flex items-center gap-2">
            <span className="inline-block h-3 w-4 rounded-sm border border-teal-300 bg-teal-500/20" />
            <span>Otras parcelas</span>
          </div>
          {hydrology && showFlowRoutes && (
            <>
              <div className="flex items-center gap-2">
                <span className="inline-block h-1 w-4 rounded bg-green-500" />
                <span>Cauce principal</span>
              </div>
              <div className="flex items-center gap-2">
                <span className="inline-block h-1 w-4 rounded bg-sky-400" />
                <span>Rutas secundarias</span>
              </div>
              <div className="flex items-center gap-2">
                <span className="inline-block h-2.5 w-2.5 rounded-full border border-white bg-orange-500" />
                <span>Punto de concentración</span>
              </div>
            </>
          )}
          {(simOverlayLayer === "flood_risk" || simOverlayLayer === "erosion_index") &&
            riskSummary && (
              <div className="pt-1">
                <div className="mb-1 text-[10px] font-semibold">
                  {simOverlayLayer === "flood_risk"
                    ? "Susceptibilidad inundación"
                    : "Índice relativo erosión"}
                </div>
                <div className="grid grid-cols-5 gap-0.5">
                  {riskSummary.palette_hex.map((hex, idx) => (
                    <span
                      key={idx}
                      className="h-2 rounded-sm border border-slate-400/40"
                      style={{ backgroundColor: hex }}
                    />
                  ))}
                </div>
                <div className="mt-0.5 flex justify-between text-[9px] text-slate-500">
                  <span>Muy baja</span>
                  <span>Media</span>
                  <span>Muy alta</span>
                </div>
              </div>
            )}
          {simOverlayLayer === "runoff_volume" && overlayUrl && (
            <div className="pt-1">
              <div className="mb-0.5 text-[10px] font-semibold">Volumen escurrimiento (m³)</div>
              <div
                className="h-2 w-full rounded"
                style={{
                  background:
                    "linear-gradient(90deg, #0f172a 0%, #0ea5e9 25%, #34d399 50%, #facc15 70%, #f97316 85%, #d946ef 100%)",
                }}
              />
              <div className="mt-0.5 flex justify-between text-[9px] text-slate-500">
                <span>Bajo</span>
                <span>Alto (escala log)</span>
              </div>
            </div>
          )}
          {simOverlayLayer === "ponding_depth" && overlayUrl && (
            <div className="pt-1">
              <div className="mb-0.5 text-[10px] font-semibold">Encharcamiento estimado (m)</div>
              <div
                className="h-2 w-full rounded"
                style={{
                  background: "linear-gradient(90deg, #7dd3fc 0%, #0ea5e9 35%, #2563eb 70%, #1e3a8a 100%)",
                }}
              />
            </div>
          )}
          {simOverlayLayer === "none" && points.length > 0 && (
            <div className="pt-1">
              <div className="mb-0.5 flex justify-between text-[10px]">
                <span>Elevación (m.s.n.m.)</span>
              </div>
              <div
                className="h-2 w-full rounded"
                style={{
                  background:
                    "linear-gradient(90deg, #440154 0%, #31688e 35%, #35b779 70%, #fde725 100%)",
                }}
              />
              <div className="mt-0.5 flex justify-between font-mono text-[10px]">
                <span>{elevRange.min.toFixed(1)} m</span>
                <span>{elevRange.max.toFixed(1)} m</span>
              </div>
            </div>
          )}
        </div>
        <div className="mt-2 border-t border-slate-200 pt-1.5 text-[10px] text-slate-500 dark:border-slate-700 dark:text-slate-400">
          {cursorCoords ? (
            <div className="font-mono">
              Lat {cursorCoords.lat.toFixed(5)} · Lon {cursorCoords.lon.toFixed(5)}
            </div>
          ) : (
            <div>WGS 84 (EPSG:4326)</div>
          )}
          <div className="mt-0.5 font-medium text-brand-700 dark:text-teal-400">{engineLabel}</div>
        </div>
      </div>
    </div>
  );
}
