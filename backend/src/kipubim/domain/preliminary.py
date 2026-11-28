"""Clasificación de las filas de un presupuesto en Excel (preliminar o de control).

La lectura del archivo es infraestructura (``infrastructure/excel.py``); aquí solo se
convierte cada fila cruda en una ``PreliminaryLine`` con su clasificación medible.
Soporta tanto presupuestos en texto libre (S10 / proyectista) como registros tabulados
con ``Código partida`` (ej. ``07_Presupuesto_con_Errores.xlsx`` del Desafío 3).
"""

from __future__ import annotations

from decimal import Decimal
from typing import NotRequired, TypedDict

from .classifier import PartidaClassifier
from .models import Candidate, Classification, ClassificationEvidence, PreliminaryLine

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
    element_id: NotRequired[str | None]
    declared_subtotal: NotRequired[Decimal | None]


def classify_rows(rows: list[BudgetRow], classifier: PartidaClassifier) -> list[PreliminaryLine]:
    results = classifier.classify_many(
        [r["description"] for r in rows],
        [r["unit"] for r in rows],
    )
    out: list[PreliminaryLine] = []
    for r, c in zip(rows, results, strict=True):
        code_hint = (r.get("item") or "").strip()
        if code_hint and code_hint in classifier.catalog.apus:
            apu = classifier.catalog.apus[code_hint]
            c = Classification(
                code=apu.code,
                name=apu.name,
                confidence=1.0,
                requires_engineer_review=False,
                status="accepted",
                evidence=ClassificationEvidence(
                    method="exact_code",
                    normalized_text=code_hint,
                    similarity_top1=1.0,
                    similarity_top2=0.0,
                    margin=1.0,
                    thresholds=classifier.thresholds,
                    candidates=[Candidate(code=apu.code, name=apu.name, similarity=1.0)],
                    flags=[],
                ),
            )
        out.append(
            PreliminaryLine(
                row=r["row"],
                item=r["item"],
                element_id=r.get("element_id"),
                description_raw=r["description"],
                unit_raw=r["unit"],
                quantity=r["quantity"],
                unit_price_pen=r["unit_price"],
                declared_subtotal_pen=r.get("declared_subtotal"),
                classification=c,
            )
        )
    return out
