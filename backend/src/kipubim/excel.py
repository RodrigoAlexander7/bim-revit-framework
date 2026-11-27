"""Lectura de presupuestos en Excel (preliminar del proyectista o control S10 exportado).

Se detecta la fila de encabezados buscando columnas tipo "Descripción", "Unidad",
"Metrado/Cantidad" y "Precio". Las filas sin metrado (títulos de capítulo) se omiten.
Cada línea se clasifica contra el catálogo con evidencia medible.
"""

from __future__ import annotations

import io
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import BinaryIO

from openpyxl import load_workbook

from .classifier import PartidaClassifier, normalize
from .models import PreliminaryLine

_HEADER_KEYS: dict[str, tuple[str, ...]] = {
    "description": ("descripcion", "partida", "concepto"),
    "unit": ("unidad", "und", "unid", "um"),
    "quantity": ("metrado", "cantidad", "cant"),
    "unit_price": ("precio unitario", "precio", "pu", "p u", "costo unitario"),
    "item": ("item", "codigo", "cod"),
}


# Pestañas del libro de datos del equipo (tools/formato.py: CONTROL y PRELIMINAR).
PRELIMINARY_SHEET = "Presupuesto preliminar"
CONTROL_SHEET = "Presupuesto control"


class ExcelFormatError(ValueError):
    pass


def _to_decimal(value) -> Decimal | None:
    if value is None or value == "":
        return None
    if isinstance(value, (int, float)):
        return Decimal(repr(value))
    try:
        return Decimal(str(value).replace(",", "").strip())
    except InvalidOperation:
        return None


def _match_header(cell_text: str) -> str | None:
    text = normalize(cell_text)
    for field, keys in _HEADER_KEYS.items():
        if any(text == k or text.startswith(k + " ") for k in keys):
            return field
    return None


def _find_header(rows: list[tuple]) -> tuple[int, dict[str, int]]:
    for r, row in enumerate(rows[:25]):
        columns: dict[str, int] = {}
        for c, value in enumerate(row):
            if value is None:
                continue
            field = _match_header(str(value))
            if field and field not in columns:
                columns[field] = c
        if "description" in columns and "quantity" in columns:
            return r, columns
    raise ExcelFormatError(
        "no se encontró la fila de encabezados (se requieren columnas 'Descripción' y 'Metrado')"
    )


def read_budget_rows(
    source: str | Path | bytes | BinaryIO, sheet: str | None = None
) -> list[dict]:
    """Filas crudas con metrado: row, item, description, unit, quantity, unit_price.

    ``sheet``: pestaña preferida. Si el archivo la tiene (libro de datos del equipo,
    ver tools/formato.py) se lee esa; si no (export de S10), la primera hoja.
    """
    if isinstance(source, bytes):
        source = io.BytesIO(source)
    wb = load_workbook(source, read_only=True, data_only=True)
    ws = wb[sheet] if sheet and sheet in wb.sheetnames else wb.worksheets[0]
    rows = list(ws.iter_rows(values_only=True))
    wb.close()
    header_idx, cols = _find_header(rows)

    out: list[dict] = []
    for offset, row in enumerate(rows[header_idx + 1 :], start=header_idx + 2):
        def cell(field: str):
            i = cols.get(field)
            return row[i] if i is not None and i < len(row) else None

        description = cell("description")
        quantity = _to_decimal(cell("quantity"))
        if not description or quantity is None:
            continue
        unit = cell("unit")
        item = cell("item")
        out.append(
            {
                "row": offset,
                "item": str(item).strip() if item is not None else None,
                "description": str(description).strip(),
                "unit": str(unit).strip() if unit is not None else None,
                "quantity": quantity,
                "unit_price": _to_decimal(cell("unit_price")),
            }
        )
    return out


def classify_budget(
    source: str | Path | bytes | BinaryIO,
    classifier: PartidaClassifier,
    sheet: str | None = None,
) -> list[PreliminaryLine]:
    rows = read_budget_rows(source, sheet)
    results = classifier.classify_many(
        [r["description"] for r in rows], [r["unit"] for r in rows]
    )
    return [
        PreliminaryLine(
            row=r["row"],
            item=r["item"],
            description_raw=r["description"],
            unit_raw=r["unit"],
            quantity=r["quantity"],
            unit_price_pen=r["unit_price"],
            classification=c,
        )
        for r, c in zip(rows, results)
    ]
