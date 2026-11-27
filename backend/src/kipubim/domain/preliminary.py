"""Clasificación de las filas de un presupuesto en Excel (preliminar o de control).

La lectura del archivo es infraestructura (``infrastructure/excel.py``); aquí solo se
convierte cada fila cruda en una ``PreliminaryLine`` con su clasificación medible.
"""

from __future__ import annotations

from decimal import Decimal
from typing import TypedDict

from .classifier import PartidaClassifier
from .models import PreliminaryLine

# Pestañas del libro de datos del equipo (infrastructure/datos/formato.py: CONTROL y
# PRELIMINAR). En un export de S10 no existen y se lee la primera hoja.
PRELIMINARY_SHEET = "Presupuesto preliminar"
CONTROL_SHEET = "Presupuesto control"


class BudgetRow(TypedDict):
    row: int
    item: str | None
    description: str
    unit: str | None
    quantity: Decimal
    unit_price: Decimal | None


def classify_rows(rows: list[BudgetRow], classifier: PartidaClassifier) -> list[PreliminaryLine]:
    results = classifier.classify_many([r["description"] for r in rows],
                                       [r["unit"] for r in rows])
    return [
        PreliminaryLine(
            row=r["row"], item=r["item"], description_raw=r["description"],
            unit_raw=r["unit"], quantity=r["quantity"], unit_price_pen=r["unit_price"],
            classification=c,
        )
        for r, c in zip(rows, results, strict=True)
    ]
