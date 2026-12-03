"""Pruebas unitarias para mapeo HSG y Número de Curva (CN) compuesto."""

from __future__ import annotations

import pytest
from hydrology_engine.cn_mapping import (
    compute_composite_cn,
    infer_hsg_from_texture,
    lookup_cn,
    resolve_practice_key,
)


def test_infer_hsg_from_texture() -> None:
    assert infer_hsg_from_texture("arenoso")[0] == "A"
    assert infer_hsg_from_texture("franco")[0] == "B"
    assert infer_hsg_from_texture("franco_arcilloso")[0] == "C"
    assert infer_hsg_from_texture("arcilloso")[0] == "D"
    with pytest.raises(ValueError):
        infer_hsg_from_texture("roca_lunar")


def test_lookup_cn_practices_reduce_runoff_potential() -> None:
    cn_conv = lookup_cn(surface_condition="vegetacion", hsg_group="C", practice="convencional")
    cn_cont = lookup_cn(surface_condition="vegetacion", hsg_group="C", practice="contorno")
    cn_terr = lookup_cn(surface_condition="vegetacion", hsg_group="C", practice="terrazas")
    assert cn_conv == 85
    assert cn_cont == 82
    assert cn_terr == 78
    assert cn_terr < cn_cont < cn_conv


def test_resolve_practice_priority() -> None:
    assert (
        resolve_practice_key("convencional", has_terraces=True, contour_farming=True) == "terrazas"
    )
    assert (
        resolve_practice_key("convencional", has_terraces=False, contour_farming=True) == "contorno"
    )
    assert (
        resolve_practice_key("cero_labranza", has_terraces=False, contour_farming=False)
        == "conservacion"
    )


def test_composite_cn_weighted_average() -> None:
    # 70% cultivo (CN=82) + 20% suelo desnudo (CN=91) + 10% caminos (CN=87)
    # = 0.7*82 + 0.2*91 + 0.1*87 = 57.4 + 18.2 + 8.7 = 84.3
    cn_c = compute_composite_cn([(0.7, 82), (0.2, 91), (0.1, 87)])
    assert cn_c == 84.3
