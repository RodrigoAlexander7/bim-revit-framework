"""Adaptador: lectura de presupuestos en Excel (preliminar del proyectista, control S10 o registros Desafío 3).

Se detecta la fila de encabezados buscando columnas tipo "Descripción"/"Código partida",
"Unidad", "Metrado/Cantidad", "Precio" y opcionalmente "ID elemento" y "Parcial declarado".
Las filas sin metrado (títulos de capítulo) se omiten.
"""

from __future__ import annotations

import io
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import BinaryIO

from openpyxl import load_workbook

from ..domain.classifier import normalize
from ..domain.preliminary import BudgetRow

_HEADER_KEYS: dict[str, tuple[str, ...]] = {
    "element_id": ("id elemento", "elementid", "element id"),
    "description": ("descripcion", "partida", "concepto"),
    "unit": ("unidad", "und", "unid", "um"),
    "quantity": ("metrado", "cantidad", "cant"),
    "unit_price": ("precio unitario", "precio", "pu", "p u", "costo unitario"),
    "declared_subtotal": ("parcial declarado", "parcial", "subtotal"),
    "item": ("codigo partida", "item", "codigo", "cod"),
}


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
        if "quantity" in columns and ("description" in columns or "item" in columns):
            return r, columns
    raise ExcelFormatError(
        "no se encontró la fila de encabezados (se requieren columnas 'Descripción' o 'Código partida' y 'Metrado/Cantidad')"
    )


def read_budget_rows(
    source: str | Path | bytes | BinaryIO, sheet: str | None = None
) -> list[BudgetRow]:
    """Filas crudas con metrado: row, item, description, unit, quantity, unit_price, element_id, declared_subtotal."""
    if isinstance(source, bytes):
        source = io.BytesIO(source)
    wb = load_workbook(source, read_only=True, data_only=True)
    ws = wb[sheet] if sheet and sheet in wb.sheetnames else wb.worksheets[0]
    rows = list(ws.iter_rows(values_only=True))
    wb.close()
    header_idx, cols = _find_header(rows)

    out: list[BudgetRow] = []
    for offset, row in enumerate(rows[header_idx + 1 :], start=header_idx + 2):
        def cell(field: str):
            i = cols.get(field)
            return row[i] if i is not None and i < len(row) else None

        description = cell("description")
        item = cell("item")
        element_id = cell("element_id")
        quantity = _to_decimal(cell("quantity"))
        if quantity is None:
            continue
        if not description:
            # Caso 07_Presupuesto_con_Errores.xlsx: no hay columna Descripción, sino ID elemento + Código partida
            if item is not None and str(item).strip():
                description = str(item).strip()
            elif element_id is not None and str(element_id).strip():
                description = f"Elemento {str(element_id).strip()} (sin código de partida)"
            else:
                continue
        unit = cell("unit")
        out.append(
            {
                "row": offset,
                "item": str(item).strip() if item is not None and str(item).strip() else None,
                "element_id": str(element_id).strip() if element_id is not None and str(element_id).strip() else None,
                "description": str(description).strip(),
                "unit": str(unit).strip() if unit is not None and str(unit).strip() else None,
                "quantity": quantity,
                "unit_price": _to_decimal(cell("unit_price")),
                "declared_subtotal": _to_decimal(cell("declared_subtotal")),
            }
        )
    return out


class ExcelBudgetReader:
    """Implementa ``application.ports.BudgetReader``."""

    def read(self, data: bytes, sheet: str | None = None) -> list[BudgetRow]:
        return read_budget_rows(data, sheet)
