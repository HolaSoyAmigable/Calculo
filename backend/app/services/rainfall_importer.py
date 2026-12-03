"""Importador CSV y Excel (.xlsx) para eventos de precipitación pluvial (RF-04)."""

from __future__ import annotations

import csv
import io
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from typing import Any

import openpyxl
from pydantic import ValidationError

from app.schemas.rainfall import RainfallEventCreate

DEPTH_ALIASES = {"total_depth_mm", "lamina_mm", "precipitacion_mm", "depth_mm", "p_mm", "lluvia_mm"}
INTENSITY_ALIASES = {"intensity_mm_h", "intensidad_mm_h", "intensidad", "i_mm_h"}
DURATION_ALIASES = {"duration_min", "duracion_min", "duracion"}
START_ALIASES = {"start_time", "inicio", "fecha_inicio", "fecha"}
END_ALIASES = {"end_time", "fin", "fecha_fin"}
NAME_ALIASES = {"name", "nombre", "evento"}

MAX_IMPORT_ERRORS = 25


@dataclass
class RainfallImportResult:
    source_format: str
    total_rows: int = 0
    events: list[RainfallEventCreate] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)

    def add_error(self, msg: str) -> None:
        if len(self.errors) < MAX_IMPORT_ERRORS:
            self.errors.append(msg)

    @property
    def rejected_count(self) -> int:
        return self.total_rows - len(self.events)


def _norm(val: Any) -> str:
    return str(val or "").strip().lower().replace(" ", "_")


def _find_col(headers: list[str], aliases: set[str]) -> int | None:
    for idx, h in enumerate(headers):
        if h in aliases:
            return idx
    return None


def _parse_optional_float(val: Any) -> float | None:
    if val is None or str(val).strip() == "":
        return None
    return float(str(val).strip().replace(",", "."))


def _parse_datetime(val: Any) -> datetime:
    if isinstance(val, datetime):
        return val if val.tzinfo is not None else val.replace(tzinfo=UTC)
    raw = str(val or "").strip()
    if not raw:
        raise ValueError("fecha vacía")
    raw_iso = raw.replace("Z", "+00:00").replace(" ", "T")
    try:
        dt = datetime.fromisoformat(raw_iso)
    except ValueError:
        for fmt in ("%Y-%m-%d", "%d/%m/%Y %H:%M", "%d/%m/%Y"):
            try:
                dt = datetime.strptime(raw, fmt)
                break
            except ValueError:
                continue
        else:
            raise ValueError(f"formato de fecha no reconocido: '{raw}'") from None
    return dt if dt.tzinfo is not None else dt.replace(tzinfo=UTC)


def _parse_rows(
    headers: list[str],
    rows: list[tuple[Any, ...]],
    source_format: str,
    *,
    station_id: Any = None,
    parcel_id: Any = None,
    data_origin: str = "measured",
) -> RainfallImportResult:
    result = RainfallImportResult(source_format=source_format)

    depth_idx = _find_col(headers, DEPTH_ALIASES)
    start_idx = _find_col(headers, START_ALIASES)
    end_idx = _find_col(headers, END_ALIASES)
    int_idx = _find_col(headers, INTENSITY_ALIASES)
    dur_idx = _find_col(headers, DURATION_ALIASES)
    name_idx = _find_col(headers, NAME_ALIASES)

    if depth_idx is None or start_idx is None:
        raise ValueError(
            "El archivo debe incluir al menos las columnas de lámina (total_depth_mm / lamina_mm) "
            "y fecha de inicio (start_time / fecha_inicio)."
        )

    for row_num, row in enumerate(rows, start=2):
        if not any(cell is not None and str(cell).strip() != "" for cell in row):
            continue
        result.total_rows += 1
        try:
            depth = _parse_optional_float(row[depth_idx])
            if depth is None:
                raise ValueError("lámina de lluvia vacía")
            start_dt = _parse_datetime(row[start_idx])
            dur = _parse_optional_float(row[dur_idx]) if dur_idx is not None else None
            intensity = _parse_optional_float(row[int_idx]) if int_idx is not None else None

            if end_idx is not None and row[end_idx] is not None and str(row[end_idx]).strip():
                end_dt = _parse_datetime(row[end_idx])
            elif dur is not None and dur > 0:
                end_dt = start_dt + timedelta(minutes=dur)
            else:
                # Si solo viene fecha + lámina + intensidad, derivar duración
                if intensity is not None and intensity > 0:
                    dur = round((depth / intensity) * 60.0, 2)
                    end_dt = start_dt + timedelta(minutes=max(1.0, dur))
                else:
                    raise ValueError("indica fecha_fin (end_time) o duracion_min")

            ev_name = (
                str(row[name_idx]).strip()
                if name_idx is not None and row[name_idx] is not None and str(row[name_idx]).strip()
                else f"Evento {start_dt.strftime('%Y-%m-%d %H:%M')}"
            )

            event = RainfallEventCreate(
                station_id=station_id,
                parcel_id=parcel_id,
                name=ev_name[:160],
                total_depth_mm=depth,
                intensity_mm_h=intensity,
                duration_min=dur,
                start_time=start_dt,
                end_time=end_dt,
                data_origin=data_origin,  # type: ignore[arg-type]
            )
            result.events.append(event)
        except (IndexError, ValueError, ValidationError) as exc:
            msg = exc.errors()[0]["msg"] if isinstance(exc, ValidationError) else str(exc)
            result.add_error(f"Fila {row_num}: {msg}")

    return result


def parse_rainfall_file(
    filename: str,
    content: bytes,
    *,
    station_id: Any = None,
    parcel_id: Any = None,
    data_origin: str = "measured",
) -> RainfallImportResult:
    ext = filename.lower().rsplit(".", 1)[-1] if "." in filename else ""

    if ext == "csv":
        text = content.decode("utf-8-sig", errors="replace")
        try:
            dialect = csv.Sniffer().sniff(text[:2048], delimiters=",;\t")
        except csv.Error:
            dialect = csv.excel
        all_rows = list(csv.reader(io.StringIO(text), dialect))
        if not all_rows:
            raise ValueError("El archivo CSV está vacío.")
        headers = [_norm(c) for c in all_rows[0]]
        data_rows = [tuple(r) for r in all_rows[1:]]
        return _parse_rows(
            headers,
            data_rows,
            "csv",
            station_id=station_id,
            parcel_id=parcel_id,
            data_origin=data_origin,
        )

    if ext == "xlsx":
        try:
            wb = openpyxl.load_workbook(io.BytesIO(content), read_only=True, data_only=True)
        except Exception as exc:
            raise ValueError(
                f"El archivo Excel (.xlsx) es inválido o está corrupto: {exc}"
            ) from exc
        try:
            ws = wb.active
            if ws is None:
                raise ValueError("El libro Excel no tiene hojas activas.")
            it = ws.iter_rows(values_only=True)
            try:
                raw_headers = next(it)
            except StopIteration as exc:
                raise ValueError("La hoja Excel está vacía.") from exc
            headers = [_norm(c) for c in raw_headers]
            data_rows = list(it)
        finally:
            wb.close()
        return _parse_rows(
            headers,
            data_rows,
            "xlsx",
            station_id=station_id,
            parcel_id=parcel_id,
            data_origin=data_origin,
        )

    raise ValueError(f"Formato no soportado '.{ext}'. Usa CSV (.csv) o Excel (.xlsx).")
