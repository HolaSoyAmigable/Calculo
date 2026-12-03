import type { DataOrigin } from "../../types/api";

interface OriginBadgeProps {
  origin: DataOrigin | string;
}

export function OriginBadge({ origin }: OriginBadgeProps) {
  if (origin === "synthetic_demo") {
    return (
      <span
        className="inline-flex items-center rounded-full border border-amber-400/60 bg-amber-100 px-2 py-0.5 text-[10px] font-semibold uppercase tracking-wide text-amber-900 dark:bg-amber-900/40 dark:text-amber-200"
        title="Datos sintéticos generados exclusivamente para demostración académica"
      >
        Demo sintético
      </span>
    );
  }
  if (origin === "estimated") {
    return (
      <span
        className="inline-flex items-center rounded-full border border-indigo-400/60 bg-indigo-100 px-2 py-0.5 text-[10px] font-semibold uppercase tracking-wide text-indigo-900 dark:bg-indigo-900/40 dark:text-indigo-200"
        title="Resultado estimado por el motor hidrológico; sujeto a incertidumbre del DEM y parámetros"
      >
        Resultado estimado
      </span>
    );
  }
  return (
    <span
      className="inline-flex items-center rounded-full border border-teal-400/60 bg-teal-100 px-2 py-0.5 text-[10px] font-semibold uppercase tracking-wide text-teal-900 dark:bg-teal-900/40 dark:text-teal-200"
      title="Dato capturado o importado directamente"
    >
      Dato medido
    </span>
  );
}
