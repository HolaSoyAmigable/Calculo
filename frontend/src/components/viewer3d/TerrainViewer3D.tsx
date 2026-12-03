import { useEffect, useMemo, useState } from "react";
import { Canvas } from "@react-three/fiber";
import { Grid, Html, Line, OrbitControls } from "@react-three/drei";
import * as THREE from "three";
import { Grid3X3, Mountain, RotateCcw } from "lucide-react";
import type { DEMMesh, HydrologyNetwork, RiskSummary, TerrainLayerType } from "../../types/api";
import { OriginBadge } from "../common/OriginBadge";

interface TerrainViewer3DProps {
  mesh: DEMMesh | null;
  activeLayer: TerrainLayerType;
  hydrology?: HydrologyNetwork | null;
  risk?: RiskSummary | null;
  riskOverlayMode?: "none" | "flood_risk" | "erosion_index";
  showFlowRoutes?: boolean;
  loading?: boolean;
}

type RGB = [number, number, number];

const VIRIDIS: RGB[] = [
  [0.267, 0.004, 0.329],
  [0.231, 0.322, 0.545],
  [0.129, 0.569, 0.549],
  [0.369, 0.788, 0.384],
  [0.992, 0.906, 0.145],
];

const CIVIDIS: RGB[] = [
  [0.0, 0.125, 0.298],
  [0.255, 0.302, 0.42],
  [0.486, 0.482, 0.471],
  [0.737, 0.686, 0.435],
  [0.992, 0.906, 0.145],
];

function sampleRamp(t: number, stops: RGB[]): RGB {
  const clamped = Math.max(0, Math.min(1, t));
  const scaled = clamped * (stops.length - 1);
  const idx0 = Math.floor(scaled);
  const idx1 = Math.min(stops.length - 1, idx0 + 1);
  const frac = scaled - idx0;
  return [
    stops[idx0][0] * (1 - frac) + stops[idx1][0] * frac,
    stops[idx0][1] * (1 - frac) + stops[idx1][1] * frac,
    stops[idx0][2] * (1 - frac) + stops[idx1][2] * frac,
  ];
}

function hexToRgb01(hex: string): RGB {
  const clean = hex.replace("#", "");
  const n = parseInt(clean, 16);
  return [((n >> 16) & 255) / 255, ((n >> 8) & 255) / 255, (n & 255) / 255];
}

function TerrainMeshObject({
  mesh,
  activeLayer,
  hydrology,
  risk,
  riskOverlayMode,
  showFlowRoutes,
  exaggeration,
  wireframe,
}: {
  mesh: DEMMesh;
  activeLayer: TerrainLayerType;
  hydrology?: HydrologyNetwork | null;
  risk?: RiskSummary | null;
  riskOverlayMode?: "none" | "flood_risk" | "erosion_index";
  showFlowRoutes?: boolean;
  exaggeration: number;
  wireframe: boolean;
}) {
  const { geometry, minPos, maxPos, flowLines3d } = useMemo(() => {
    const { nx, ny, width_m, height_m, elevation_min_m, elevation_max_m } = mesh;
    const maxSpan = Math.max(width_m, height_m, 1);
    const sceneScale = 12 / maxSpan; // normalizar terreno a ~12 unidades 3D
    const sceneW = width_m * sceneScale;
    const sceneH = height_m * sceneScale;

    const elevSpan = Math.max(elevation_max_m - elevation_min_m, 0.01);
    const slopeDegMax = Math.max(mesh.slope_deg_max, 15);
    const slopePctMax = Math.max(mesh.slope_pct_max, 25);
    const depMax = Math.max(mesh.depression_max_depth_m, 0.5);

    const positions = new Float32Array(nx * ny * 3);
    const colors = new Float32Array(nx * ny * 3);
    const valid = new Uint8Array(nx * ny);

    const layer = activeLayer === "none" ? "elevation" : activeLayer;
    const riskClasses =
      risk && riskOverlayMode && riskOverlayMode !== "none"
        ? riskOverlayMode === "flood_risk"
          ? risk.mesh_risk_classes.flood_classes
          : risk.mesh_risk_classes.erosion_classes
        : null;
    const riskPaletteRgb = (risk?.palette_hex ?? []).map(hexToRgb01);

    for (let r = 0; r < ny; r++) {
      for (let c = 0; c < nx; c++) {
        const idx = r * nx + c;
        const elev = mesh.elevations[idx];
        const x = (c / Math.max(1, nx - 1) - 0.5) * sceneW;
        const z = (r / Math.max(1, ny - 1) - 0.5) * sceneH;

        if (elev === null || elev === undefined) {
          positions[idx * 3] = x;
          positions[idx * 3 + 1] = 0;
          positions[idx * 3 + 2] = z;
          valid[idx] = 0;
          continue;
        }

        valid[idx] = 1;
        const y = (elev - elevation_min_m) * sceneScale * exaggeration;
        positions[idx * 3] = x;
        positions[idx * 3 + 1] = y;
        positions[idx * 3 + 2] = z;

        let rgb: RGB;
        if (riskClasses && riskClasses.length === nx * ny && riskPaletteRgb.length === 5) {
          const cls = riskClasses[idx];
          rgb = cls >= 1 && cls <= 5 ? riskPaletteRgb[cls - 1] : [0.5, 0.5, 0.5];
        } else if (layer === "slope_deg") {
          const v = mesh.slope_deg[idx] ?? 0;
          rgb = sampleRamp(v / slopeDegMax, CIVIDIS);
        } else if (layer === "slope_pct") {
          const v = mesh.slope_pct[idx] ?? 0;
          rgb = sampleRamp(v / slopePctMax, CIVIDIS);
        } else if (layer === "depressions") {
          const d = mesh.depression_depth_m[idx] ?? 0;
          if (d > 0.01) {
            const t = Math.min(1, d / depMax);
            // Azul brillante accesible para zonas bajas/depresiones
            rgb = [0.12 - 0.06 * t, 0.65 - 0.35 * t, 0.98 - 0.2 * t];
          } else {
            const hNorm = (elev - elevation_min_m) / elevSpan;
            const shade = 0.42 + 0.35 * hNorm;
            rgb = [shade, shade * 0.98, shade * 0.93];
          }
        } else {
          rgb = sampleRamp((elev - elevation_min_m) / elevSpan, VIRIDIS);
        }

        colors[idx * 3] = rgb[0];
        colors[idx * 3 + 1] = rgb[1];
        colors[idx * 3 + 2] = rgb[2];
      }
    }

    const indices: number[] = [];
    for (let r = 0; r < ny - 1; r++) {
      for (let c = 0; c < nx - 1; c++) {
        const a = r * nx + c;
        const b = a + 1;
        const d = (r + 1) * nx + c;
        const e = d + 1;
        if (valid[a] && valid[b] && valid[d]) {
          indices.push(a, d, b);
        }
        if (valid[b] && valid[d] && valid[e]) {
          indices.push(b, d, e);
        }
      }
    }

    const geo = new THREE.BufferGeometry();
    geo.setAttribute("position", new THREE.BufferAttribute(positions, 3));
    geo.setAttribute("color", new THREE.BufferAttribute(colors, 3));
    geo.setIndex(indices);
    geo.computeVertexNormals();

    const cellToPos = (cell: { row: number; col: number; elevation_m: number }): [number, number, number] => [
      (cell.col / Math.max(1, nx - 1) - 0.5) * sceneW,
      (cell.elevation_m - elevation_min_m) * sceneScale * exaggeration,
      (cell.row / Math.max(1, ny - 1) - 0.5) * sceneH,
    ];

    const flowLines3d =
      hydrology && showFlowRoutes
        ? hydrology.flow_paths_3d
            .filter((p) => p.points.length >= 2)
            .map((path) => ({
              isMain: path.is_main_channel,
              coords: path.points.map((pt): [number, number, number] => [
                (pt.u - 0.5) * sceneW,
                (pt.elevation_m - elevation_min_m) * sceneScale * exaggeration + 0.08,
                (pt.v - 0.5) * sceneH,
              ]),
            }))
        : [];

    return {
      geometry: geo,
      minPos: cellToPos(mesh.min_cell),
      maxPos: cellToPos(mesh.max_cell),
      flowLines3d,
    };
  }, [mesh, activeLayer, hydrology, risk, riskOverlayMode, showFlowRoutes, exaggeration]);

  useEffect(() => {
    return () => {
      geometry.dispose();
    };
  }, [geometry]);

  return (
    <group>
      <mesh geometry={geometry} receiveShadow castShadow>
        <meshStandardMaterial
          vertexColors
          roughness={0.78}
          metalness={0.05}
          side={THREE.DoubleSide}
          wireframe={wireframe}
        />
      </mesh>

      {/* Rutas de escurrimiento superpuestas sobre el 3D (RF-05) */}
      {flowLines3d.map((line, i) => (
        <Line
          key={i}
          points={line.coords}
          color={line.isMain ? "#22c55e" : "#38bdf8"}
          lineWidth={line.isMain ? 3.5 : 1.8}
        />
      ))}

      {/* Marcador punto más alto */}
      <group position={maxPos}>
        <mesh position={[0, 0.25, 0]}>
          <sphereGeometry args={[0.14, 16, 16]} />
          <meshStandardMaterial color="#f59e0b" emissive="#b45309" emissiveIntensity={0.4} />
        </mesh>
        <Html position={[0, 0.65, 0]} center distanceFactor={14}>
          <div className="whitespace-nowrap rounded bg-amber-950/90 px-2 py-0.5 text-[10px] font-bold text-amber-200 shadow">
            Máx: {mesh.max_cell.elevation_m.toFixed(1)} m
          </div>
        </Html>
      </group>

      {/* Marcador punto más bajo */}
      <group position={minPos}>
        <mesh position={[0, 0.25, 0]}>
          <sphereGeometry args={[0.14, 16, 16]} />
          <meshStandardMaterial color="#38bdf8" emissive="#0284c7" emissiveIntensity={0.4} />
        </mesh>
        <Html position={[0, 0.65, 0]} center distanceFactor={14}>
          <div className="whitespace-nowrap rounded bg-sky-950/90 px-2 py-0.5 text-[10px] font-bold text-sky-200 shadow">
            Mín: {mesh.min_cell.elevation_m.toFixed(1)} m
          </div>
        </Html>
      </group>
    </group>
  );
}

export function TerrainViewer3D({
  mesh,
  activeLayer,
  hydrology = null,
  risk = null,
  riskOverlayMode = "none",
  showFlowRoutes = true,
  loading,
}: TerrainViewer3DProps) {
  const [exaggeration, setExaggeration] = useState(2.5);
  const [wireframe, setWireframe] = useState(false);
  const [camKey, setCamKey] = useState(0);

  if (loading) {
    return (
      <div className="flex h-full items-center justify-center rounded-lg border border-slate-200 bg-slate-900 text-sm text-slate-300 dark:border-slate-800">
        Construyendo modelo tridimensional del terreno...
      </div>
    );
  }

  if (!mesh) {
    return (
      <div className="flex h-full flex-col items-center justify-center rounded-lg border border-dashed border-slate-300 bg-slate-900/95 p-6 text-center text-slate-300 dark:border-slate-700">
        <Mountain className="mb-3 h-10 w-10 text-teal-400 opacity-70" />
        <p className="text-sm font-semibold">Sin DEM seleccionado para visualización 3D</p>
        <p className="mt-1 max-w-sm text-xs text-slate-400">
          En el panel derecho abre la pestaña <strong>Terreno y DEM</strong> para generar un DEM por
          interpolación (IDW / TIN / Kriging) o subir un GeoTIFF.
        </p>
      </div>
    );
  }

  const effectiveLayer = activeLayer === "none" ? "elevation" : activeLayer;
  const legendTitle =
    effectiveLayer === "slope_deg"
      ? "Pendiente (grados °)"
      : effectiveLayer === "slope_pct"
        ? "Pendiente (%)"
        : effectiveLayer === "depressions"
          ? "Depresiones / Zonas bajas (m)"
          : "Elevación (m.s.n.m.)";

  const gradientCss =
    effectiveLayer === "depressions"
      ? "linear-gradient(90deg, #6b7280 0%, #38bdf8 40%, #0284c7 75%, #1e3a8a 100%)"
      : effectiveLayer === "slope_deg" || effectiveLayer === "slope_pct"
        ? "linear-gradient(90deg, #00204c 0%, #414d6b 25%, #7c7b78 50%, #bcaf6f 75%, #fde725 100%)"
        : "linear-gradient(90deg, #440154 0%, #3b528b 25%, #21918c 50%, #5ec962 75%, #fde725 100%)";

  const legendMin =
    effectiveLayer === "elevation" ? `${mesh.elevation_min_m.toFixed(1)} m` : "0";
  const legendMax =
    effectiveLayer === "slope_deg"
      ? `${mesh.slope_deg_max.toFixed(1)}°`
      : effectiveLayer === "slope_pct"
        ? `${mesh.slope_pct_max.toFixed(1)} %`
        : effectiveLayer === "depressions"
          ? `${mesh.depression_max_depth_m.toFixed(2)} m`
          : `${mesh.elevation_max_m.toFixed(1)} m`;

  return (
    <div className="relative h-full w-full overflow-hidden rounded-lg border border-slate-200 bg-slate-950 dark:border-slate-800">
      <Canvas
        key={camKey}
        shadows
        camera={{ position: [9, 8.5, 9], fov: 45, near: 0.1, far: 200 }}
      >
        <color attach="background" args={["#0b1220"]} />
        <ambientLight intensity={0.55} />
        <hemisphereLight args={["#dbeafe", "#1e293b", 0.5]} />
        <directionalLight position={[12, 18, 10]} intensity={1.15} castShadow />
        <directionalLight position={[-10, 8, -10]} intensity={0.35} />

        <TerrainMeshObject
          mesh={mesh}
          activeLayer={activeLayer}
          hydrology={hydrology}
          risk={risk}
          riskOverlayMode={riskOverlayMode}
          showFlowRoutes={showFlowRoutes}
          exaggeration={exaggeration}
          wireframe={wireframe}
        />

        <Grid
          position={[0, -0.05, 0]}
          args={[18, 18]}
          cellSize={1}
          cellThickness={0.5}
          cellColor="#1e293b"
          sectionSize={3}
          sectionThickness={1}
          sectionColor="#334155"
          fadeDistance={28}
        />
        <OrbitControls makeDefault enableDamping dampingFactor={0.08} maxPolarAngle={Math.PI / 2.05} />
      </Canvas>

      {/* Controles 3D superior izquierdo */}
      <div className="absolute left-3 top-3 z-10 flex flex-wrap items-center gap-2 rounded-lg border border-slate-700/80 bg-slate-900/90 px-3 py-2 text-xs text-slate-100 shadow-lg backdrop-blur">
        <div className="flex items-center gap-2">
          <span className="text-[11px] text-slate-300">Exageración Z:</span>
          <input
            type="range"
            min={0.5}
            max={8}
            step={0.5}
            value={exaggeration}
            onChange={(e) => setExaggeration(Number(e.target.value))}
            className="w-24 accent-teal-400"
          />
          <span className="w-8 font-mono font-bold text-teal-300">{exaggeration.toFixed(1)}×</span>
        </div>

        <button
          type="button"
          onClick={() => setWireframe((w) => !w)}
          className={`inline-flex items-center gap-1 rounded px-2 py-1 text-[11px] font-medium transition ${
            wireframe
              ? "bg-teal-600 text-white"
              : "bg-slate-800 text-slate-300 hover:bg-slate-700"
          }`}
        >
          <Grid3X3 className="h-3.5 w-3.5" />
          Malla
        </button>

        <button
          type="button"
          onClick={() => setCamKey((k) => k + 1)}
          className="inline-flex items-center gap-1 rounded bg-slate-800 px-2 py-1 text-[11px] text-slate-300 hover:bg-slate-700"
          title="Restablecer cámara 3D"
        >
          <RotateCcw className="h-3.5 w-3.5" />
          Centrar
        </button>
      </div>

      {/* Info superior derecha */}
      <div className="absolute right-3 top-3 z-10 flex flex-col items-end gap-1">
        <OriginBadge origin={mesh.data_origin} />
        <div className="rounded bg-slate-900/85 px-2 py-1 font-mono text-[10px] text-slate-300">
          {mesh.width_m.toFixed(0)} m × {mesh.height_m.toFixed(0)} m · {mesh.nx}×{mesh.ny} vértices
        </div>
      </div>

      {/* Leyenda y pie inferior */}
      <div className="absolute bottom-3 left-3 z-10 rounded-lg border border-slate-700/80 bg-slate-900/90 px-3 py-2 text-[10px] text-slate-300 backdrop-blur">
        Arrastrar: rotar · Clic derecho: desplazar · Rueda: zoom
      </div>

      <div className="absolute bottom-3 right-3 z-10 w-60 rounded-lg border border-slate-700/80 bg-slate-900/95 p-2.5 text-xs text-slate-100 shadow-lg backdrop-blur">
        {risk && riskOverlayMode !== "none" ? (
          <>
            <div className="mb-1.5 text-[11px] font-semibold">
              {riskOverlayMode === "flood_risk"
                ? "Susceptibilidad a inundación (5 clases)"
                : "Índice relativo de erosión (5 clases)"}
            </div>
            <div className="grid grid-cols-5 gap-1">
              {risk.palette_hex.map((hex, idx) => (
                <div
                  key={idx}
                  className="h-2.5 rounded-sm border border-slate-600/60"
                  style={{ backgroundColor: hex }}
                />
              ))}
            </div>
            <div className="mt-1 flex justify-between text-[9px] text-slate-300">
              <span>Muy baja</span>
              <span>Media</span>
              <span>Muy alta</span>
            </div>
          </>
        ) : (
          <>
            <div className="mb-1 flex items-center justify-between text-[11px] font-semibold">
              <span>{legendTitle}</span>
            </div>
            <div className="h-2.5 w-full rounded" style={{ background: gradientCss }} />
            <div className="mt-1 flex justify-between font-mono text-[10px] text-slate-300">
              <span>{legendMin}</span>
              <span>{legendMax}</span>
            </div>
          </>
        )}
        <div className="mt-2 border-t border-slate-800 pt-1.5 text-[10px] text-teal-400">
          {mesh.engine_version}
        </div>
      </div>
    </div>
  );
}
