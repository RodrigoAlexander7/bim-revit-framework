"""El lector de presupuestos elige la pestaña correcta del libro de datos del equipo."""

from decimal import Decimal

from openpyxl import Workbook

from kipubim.domain.preliminary import CONTROL_SHEET, PRELIMINARY_SHEET
from kipubim.infrastructure.excel import read_budget_rows

HEADERS = ["Código de partida *", "Descripción *", "Unidad *", "Metrado *",
           "Precio unitario (S/) *", "Parcial (S/)"]


def _libro(tmp_path):
    wb = Workbook()
    wb.active.title = "LEEME"
    wb.active["A1"] = "Instrucciones, sin tabla de presupuesto"
    for nombre, metrado in [(CONTROL_SHEET, 12.5), (PRELIMINARY_SHEET, 10)]:
        ws = wb.create_sheet(nombre)
        ws.append(HEADERS)
        # Fila de ejemplo sin metrado: no debe contarse.
        ws.append(["OE.2.3.7.1", "EJEMPLO — Concreto", "m3", None, 485.6, None])
        ws.append(["OE.2.3.7.1", "Concreto en columnas", "m3", metrado, 485.6, None])
    ruta = tmp_path / "datos.xlsx"
    wb.save(ruta)
    return ruta


def test_lee_la_pestana_pedida(tmp_path):
    ruta = _libro(tmp_path)
    control = read_budget_rows(ruta, CONTROL_SHEET)
    preliminar = read_budget_rows(ruta, PRELIMINARY_SHEET)
    assert [r["quantity"] for r in control] == [Decimal("12.5")]
    assert [r["quantity"] for r in preliminar] == [Decimal("10")]
    assert control[0]["item"] == "OE.2.3.7.1"
    assert control[0]["row"] == 3


def test_sin_la_pestana_usa_la_primera_hoja(tmp_path):
    wb = Workbook()
    wb.active.append(HEADERS)
    wb.active.append(["OE.2.3.7.1", "Concreto", "m3", 3, 485.6, None])
    ruta = tmp_path / "s10.xlsx"
    wb.save(ruta)
    assert len(read_budget_rows(ruta, CONTROL_SHEET)) == 1
