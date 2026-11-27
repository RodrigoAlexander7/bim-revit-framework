"""Lector y revisor de DXF."""

import math

import pytest
from conftest import SAMPLES

from kipubim.infrastructure.dxf import polygon_area, read_dxf, rectangle_sides


def test_rectangulo_girado():
    a = math.radians(30)
    pts = [(0, 0), (5 * math.cos(a), 5 * math.sin(a)),
           (5 * math.cos(a) - 0.15 * math.sin(a), 5 * math.sin(a) + 0.15 * math.cos(a)),
           (-0.15 * math.sin(a), 0.15 * math.cos(a))]
    length, thickness = rectangle_sides(pts)
    assert length == pytest.approx(5.0) and thickness == pytest.approx(0.15)
    assert polygon_area(pts) == pytest.approx(0.75)


def test_l_no_es_rectangulo():
    assert rectangle_sides([(0, 0), (3, 0), (3, 2), (1, 2), (1, 1), (0, 1)]) is None


def test_plano_de_ejemplo():
    payload, rep = read_dxf(SAMPLES / "plano_nivel2.dxf", project_id="p", level="Nivel 2",
                            elevation_m=3.0, height_m=2.5)
    assert rep.ok and rep.layers == {"MUROS": 6, "COLUMNAS": 4, "LOSAS": 1}
    assert all(e.source_type == "cad_2d" and e.level == "Nivel 2" for e in payload.elements)
    walls = {round(e.geometry.length_m, 2) for e in payload.elements if e.category == "Walls"}
    assert 6.0 in walls  # el desfase sembrado del muro #8492
    slab = next(e for e in payload.elements if e.category == "Floors")
    assert slab.geometry.area_m2 == pytest.approx(80.0)
    assert slab.geometry.bbox_min[2] == 3.0
    col = next(e for e in payload.elements if e.category == "Structural Columns")
    assert col.geometry.lateral_area_m2 == pytest.approx(1.6 * 2.5)
    assert col.element_id.startswith("DXF-")


def test_plano_con_errores_explica_cada_problema():
    payload, rep = read_dxf(SAMPLES / "plano_con_errores.dxf", project_id="p", level="N1")
    assert not rep.ok
    text = " ".join(rep.errors)
    assert "no está cerrada" in text and "líneas sueltas" in text
    assert "no es un rectángulo" in text and "bloque" in text
    assert any("milímetros" in w for w in rep.warnings)
    assert any("«Muros»" in w for w in rep.warnings)
    # La columna bien dibujada se leyó y se convirtió de mm a m.
    (col,) = payload.elements
    assert col.geometry.width_m == pytest.approx(0.4)


def test_archivo_que_no_es_dxf():
    payload, rep = read_dxf(b"esto no es un dxf", project_id="p", level="N1")
    assert not rep.ok and not payload.elements
