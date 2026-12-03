"""Mapeo de textura de suelo a Grupo Hidrológico (HSG A/B/C/D) y Número de Curva (NRCS TR-55).

Referencias:
- USDA-NRCS (1986). Urban Hydrology for Small Watersheds, Technical Release 55 (TR-55).
- Chow, V. T., Maidment, D. R., & Mays, L. W. (1988). Applied Hydrology.
"""

from __future__ import annotations

from dataclasses import dataclass

# Texturas estándar -> (HSG sugerido, infiltración típica mm/h, permeabilidad típica cm/h)
SOIL_TEXTURE_DEFAULTS: dict[str, tuple[str, float, float]] = {
    "arenoso": ("A", 25.0, 12.0),
    "franco_arenoso": ("A", 18.0, 6.0),
    "franco": ("B", 10.0, 2.5),
    "limoso": ("B", 8.0, 1.8),
    "franco_limoso": ("B", 7.5, 1.5),
    "franco_arcilloso": ("C", 3.5, 0.5),
    "arcillo_limoso": ("D", 1.5, 0.2),
    "arcilloso": ("D", 1.0, 0.12),
}


@dataclass(frozen=True, slots=True)
class CNRule:
    surface_condition: str
    practice: str
    hsg_group: str
    cn_value: int
    description: str


# Tabla base NRCS TR-55 (condición de humedad antecedente AMC II)
DEFAULT_CN_RULES: list[CNRule] = [
    # Suelo desnudo / barbecho
    CNRule("suelo_desnudo", "convencional", "A", 77, "Suelo desnudo / barbecho sin residuo"),
    CNRule("suelo_desnudo", "convencional", "B", 86, "Suelo desnudo / barbecho sin residuo"),
    CNRule("suelo_desnudo", "convencional", "C", 91, "Suelo desnudo / barbecho sin residuo"),
    CNRule("suelo_desnudo", "convencional", "D", 94, "Suelo desnudo / barbecho sin residuo"),
    CNRule("suelo_desnudo", "conservacion", "A", 74, "Barbecho con residuo superficial"),
    CNRule("suelo_desnudo", "conservacion", "B", 83, "Barbecho con residuo superficial"),
    CNRule("suelo_desnudo", "conservacion", "C", 88, "Barbecho con residuo superficial"),
    CNRule("suelo_desnudo", "conservacion", "D", 90, "Barbecho con residuo superficial"),
    # Cultivo / vegetación agrícola en surcos rectos (convencional)
    CNRule("vegetacion", "convencional", "A", 67, "Cultivo en surcos rectos (condición buena)"),
    CNRule("vegetacion", "convencional", "B", 78, "Cultivo en surcos rectos (condición buena)"),
    CNRule("vegetacion", "convencional", "C", 85, "Cultivo en surcos rectos (condición buena)"),
    CNRule("vegetacion", "convencional", "D", 89, "Cultivo en surcos rectos (condición buena)"),
    # Cultivo con labranza de conservación / cero labranza o contorno
    CNRule("vegetacion", "contorno", "A", 65, "Cultivo en surcos a nivel (contorno)"),
    CNRule("vegetacion", "contorno", "B", 75, "Cultivo en surcos a nivel (contorno)"),
    CNRule("vegetacion", "contorno", "C", 82, "Cultivo en surcos a nivel (contorno)"),
    CNRule("vegetacion", "contorno", "D", 86, "Cultivo en surcos a nivel (contorno)"),
    # Cultivo en contorno + terrazas
    CNRule("vegetacion", "terrazas", "A", 62, "Cultivo en contorno con terrazas"),
    CNRule("vegetacion", "terrazas", "B", 71, "Cultivo en contorno con terrazas"),
    CNRule("vegetacion", "terrazas", "C", 78, "Cultivo en contorno con terrazas"),
    CNRule("vegetacion", "terrazas", "D", 81, "Cultivo en contorno con terrazas"),
    # Cultivo con labranza de conservación / rastrojo
    CNRule("rastrojo", "conservacion", "A", 64, "Cobertura con rastrojo / cero labranza"),
    CNRule("rastrojo", "conservacion", "B", 75, "Cobertura con rastrojo / cero labranza"),
    CNRule("rastrojo", "conservacion", "C", 82, "Cobertura con rastrojo / cero labranza"),
    CNRule("rastrojo", "conservacion", "D", 85, "Cobertura con rastrojo / cero labranza"),
    # Pastizal / pradera
    CNRule("pastizal", "convencional", "A", 49, "Pastizal o pradera en condición regular-buena"),
    CNRule("pastizal", "convencional", "B", 69, "Pastizal o pradera en condición regular-buena"),
    CNRule("pastizal", "convencional", "C", 79, "Pastizal o pradera en condición regular-buena"),
    CNRule("pastizal", "convencional", "D", 84, "Pastizal o pradera en condición regular-buena"),
    # Caminos rurales / terracería
    CNRule("caminos", "convencional", "A", 72, "Caminos agrícolas de terracería"),
    CNRule("caminos", "convencional", "B", 82, "Caminos agrícolas de terracería"),
    CNRule("caminos", "convencional", "C", 87, "Caminos agrícolas de terracería"),
    CNRule("caminos", "convencional", "D", 89, "Caminos agrícolas de terracería"),
    # Otra superficie (impermeable parcial / patios)
    CNRule("otra", "convencional", "A", 74, "Otra condición de superficie agrícola"),
    CNRule("otra", "convencional", "B", 82, "Otra condición de superficie agrícola"),
    CNRule("otra", "convencional", "C", 87, "Otra condición de superficie agrícola"),
    CNRule("otra", "convencional", "D", 90, "Otra condición de superficie agrícola"),
]


def infer_hsg_from_texture(texture: str) -> tuple[str, float, float]:
    """Devuelve (HSG, infiltración mm/h, permeabilidad cm/h) para una textura dada."""
    key = texture.strip().lower().replace(" ", "_")
    if key not in SOIL_TEXTURE_DEFAULTS:
        raise ValueError(
            f"Textura de suelo no reconocida: '{texture}'. "
            f"Opciones: {', '.join(SOIL_TEXTURE_DEFAULTS)}."
        )
    return SOIL_TEXTURE_DEFAULTS[key]


def resolve_practice_key(
    tillage_type: str = "convencional",
    has_terraces: bool = False,
    contour_farming: bool = False,
) -> str:
    """Traduce las prácticas agrícolas a la clave de búsqueda de la tabla CN."""
    if has_terraces:
        return "terrazas"
    if contour_farming:
        return "contorno"
    if tillage_type in {"conservacion", "cero_labranza"}:
        return "conservacion"
    return "convencional"


def lookup_cn(
    *,
    surface_condition: str,
    hsg_group: str,
    practice: str = "convencional",
    custom_table: list[tuple[str, str, str, int]] | None = None,
) -> int:
    """Obtiene el Número de Curva (CN) desde una tabla personalizada o la tabla TR-55 base.

    Args:
        surface_condition: suelo_desnudo | vegetacion | rastrojo | pastizal | caminos | otra
        hsg_group: A | B | C | D
        practice: convencional | conservacion | contorno | terrazas
        custom_table: lista opcional de tuplas (surface_condition, practice, hsg_group, cn_value)
    """
    hsg = hsg_group.strip().upper()
    if hsg not in {"A", "B", "C", "D"}:
        raise ValueError(
            f"Grupo Hidrológico del Suelo inválido: '{hsg_group}'. Debe ser A, B, C o D."
        )

    surf = surface_condition.strip().lower()
    prac = practice.strip().lower()

    entries: list[tuple[str, str, str, int]] = (
        custom_table
        if custom_table is not None
        else [(r.surface_condition, r.practice, r.hsg_group, r.cn_value) for r in DEFAULT_CN_RULES]
    )

    # 1. Coincidencia exacta (superficie + práctica + HSG)
    for s, p, g, cn in entries:
        if s == surf and p == prac and g == hsg:
            return int(cn)

    # 2. Fallback a práctica convencional para esa misma superficie y HSG
    for s, p, g, cn in entries:
        if s == surf and p == "convencional" and g == hsg:
            # Si había conservación/contorno/terrazas y no hay regla específica, aplicar ajuste leve
            adj = -4 if prac == "terrazas" else (-2 if prac in {"contorno", "conservacion"} else 0)
            return max(30, min(98, int(cn) + adj))

    # 3. Fallback genérico para el HSG
    fallback_by_hsg = {"A": 67, "B": 78, "C": 85, "D": 89}
    return fallback_by_hsg[hsg]


def compute_composite_cn(items: list[tuple[float, float]]) -> float:
    """Calcula el Número de Curva compuesto ponderado por área: CN_c = sum(w_i * CN_i) / sum(w_i).

    Args:
        items: lista de pares (area_fraction_or_weight, cn_value)
    """
    if not items:
        raise ValueError("Se requiere al menos un elemento (peso, CN) para calcular CN compuesto.")

    total_weight = 0.0
    weighted_sum = 0.0
    for weight, cn in items:
        if weight <= 0:
            raise ValueError("La fracción de área debe ser positiva.")
        if not (30.0 <= cn <= 99.0):
            raise ValueError(f"CN fuera de rango válido [30, 99]: {cn}")
        total_weight += weight
        weighted_sum += weight * cn

    return round(weighted_sum / total_weight, 2)
