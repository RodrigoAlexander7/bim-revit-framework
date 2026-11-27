"""Libro del equipo: plantilla, validador y conversor (incluye la prueba de ida y vuelta)."""

import io
from decimal import Decimal

import pytest

from kipubim.domain.formulas import evaluate
from kipubim.infrastructure.datos import formato as F
from kipubim.infrastructure.datos.convertir import DatosInvalidos, convertir
from kipubim.infrastructure.datos.exportar import base_y_factor, filas_catalogo
from kipubim.infrastructure.datos.plantilla import escribir_filas, libro_vacio
from kipubim.infrastructure.datos.validar import validar

PROBE = {"length_m": 2.0, "height_m": 3.0, "thickness_m": 0.2, "width_m": 0.4,
         "area_m2": 5.0, "lateral_area_m2": 7.0, "volume_m3": 11.0}


def _guardar(wb) -> io.BytesIO:
    buf = io.BytesIO()
    wb.save(buf)
    buf.seek(0)
    return buf


def _libro_desde_catalogo(catalog, extra: dict | None = None) -> io.BytesIO:
    wb = libro_vacio()
    for hoja, filas in filas_catalogo(list(catalog.apus.values())).items():
        escribir_filas(wb, hoja, filas)
    for hoja, filas in (extra or {}).items():
        escribir_filas(wb, hoja, filas)
    return _guardar(wb)


def test_plantilla_vacia_no_tiene_errores():
    rep = validar(_guardar(libro_vacio()))
    assert rep.total_errores == 0
    assert rep.total_avisos > 0  # pestañas vacías: solo avisos


def test_base_y_factor():
    assert base_y_factor("volume_m3 * 1.3 * 1.25") == ("volumen (m3)", 1.625)
    assert base_y_factor("lateral_area_m2") == ("área lateral (m2)", 1.0)
    assert base_y_factor("4") == ("por elemento (und)", 4.0)


def test_ida_y_vuelta_del_catalogo(catalog):
    datos, rep = convertir(_libro_desde_catalogo(catalog))
    assert rep.total_errores == 0
    nuevo = {a.code: a for a in datos.catalog}
    assert set(nuevo) == set(catalog.apus)
    for code, orig in catalog.apus.items():
        conv = nuevo[code]
        assert conv.unit == orig.unit and conv.name == orig.name
        assert conv.unit_price_pen == orig.unit_price_pen, code
        assert conv.components == orig.components
        assert conv.waste_factor_pct == (orig.waste_factor_pct or 0.0)
        assert conv.labor_hours_per_unit == orig.labor_hours_per_unit
        assert conv.aliases == orig.aliases
        assert conv.norm_reference == orig.norm_reference
        if orig.quantity_formula:
            assert evaluate(conv.quantity_formula, PROBE) == pytest.approx(
                evaluate(orig.quantity_formula, PROBE))
            cats = [c for c in orig.applies_to.categories if not c.startswith("OST_")]
            assert conv.applies_to.categories == cats
            assert conv.applies_to.material_keywords == orig.applies_to.material_keywords
        assert [(g.code, g.condition) for g in conv.ghost_dependencies] == [
            (g.code, g.condition) for g in orig.ghost_dependencies]
        for g_conv, g_orig in zip(conv.ghost_dependencies, orig.ghost_dependencies):
            assert evaluate(g_conv.formula, PROBE) == pytest.approx(evaluate(g_orig.formula, PROBE))


def test_convertir_escenarios_y_errores(catalog):
    extra = {
        F.ESCENARIOS: [{"id": "ESC-01", "nombre": "Alza del acero", "tipo": "Variación de precio",
                        "partida": "TODAS", "componente": "Materiales", "variacion": 15,
                        "supuesto": "sube", "fuente": "boletín"}],
        F.ERRORES: [{"id": "ERR-01", "version": "v1", "tipo": "Duplicidad",
                     "donde": "Modelo Revit", "element_id": 3108, "partida": "OE.2.3.7.1",
                     "descripcion": "columna duplicada", "esperado": "alerta", "impacto": 650}],
    }
    datos, _ = convertir(_libro_desde_catalogo(catalog, extra))
    esc = datos.scenarios[0]
    assert (esc.kind, esc.part_code, esc.component, esc.change_pct) == (
        "price_change", "TODAS", "materiales_pen", 15.0)
    err = datos.seeded_errors[0]
    assert (err.type, err.element_id, err.expected_impact_pen) == ("duplicate", "3108",
                                                                   Decimal("650.0"))


def test_no_convierte_si_hay_errores(catalog):
    wb = libro_vacio()
    escribir_filas(wb, F.APUS, [{"codigo": "OE.1", "nombre": "x", "unidad": "M3"}])
    with pytest.raises(DatosInvalidos) as exc:
        convertir(_guardar(wb))
    assert exc.value.reporte.total_errores > 0
