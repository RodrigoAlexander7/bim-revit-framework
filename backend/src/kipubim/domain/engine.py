"""Motor determinista de costos.

La IA nunca suma ni multiplica: aquí se calcula todo con ``Decimal`` a partir de fórmulas
auditables del catálogo. Cada línea guarda su traza completa:
``Costo → Partida → APU (fuente) → Fórmula de metrado → ElementId``.

Asignación de la partida base de cada elemento:
1. Regla determinista del catálogo (``applies_to``: categoría + palabras clave de material).
2. Si ninguna regla aplica (ej. familia genérica mal nombrada), el clasificador IA propone
   la partida a partir de ``family_name``/``type_name``/``material``. Si no supera los
   umbrales, la línea se marca ``ai_review`` y requiere aprobación del ingeniero.
"""

from __future__ import annotations

from decimal import ROUND_HALF_UP, Decimal

from .catalog import Catalog
from .classifier import PartidaClassifier
from .formulas import (
    MissingVariable,
    condition_holds,
    element_variables,
    evaluate,
)
from .models import (
    APU,
    BudgetLine,
    Classification,
    Element,
    ModelBudget,
    SyncPayload,
    UnassignedElement,
)

QTY_STEP = Decimal("0.0001")
PEN_STEP = Decimal("0.01")


def money(value: Decimal) -> Decimal:
    return value.quantize(PEN_STEP, rounding=ROUND_HALF_UP)


def qty(value: float) -> Decimal:
    return Decimal(repr(value)).quantize(QTY_STEP, rounding=ROUND_HALF_UP)


def _rule_match(element: Element, catalog: Catalog) -> APU | None:
    material = (element.material or "").lower()
    for apu in catalog.base_apus():
        rule = apu.applies_to
        if rule is None or element.category not in rule.categories:
            continue
        if rule.material_keywords and not any(k.lower() in material for k in rule.material_keywords):
            continue
        return apu
    return None


def _element_text(element: Element) -> str:
    parts = [element.family_name, element.type_name, element.material or ""]
    return " ".join(p for p in parts if p).replace("_", " ")


class CostEngine:
    def __init__(self, catalog: Catalog, classifier: PartidaClassifier):
        self.catalog = catalog
        self.classifier = classifier
        self._base_codes = [a.code for a in catalog.base_apus()]

    def build_budget(self, payload: SyncPayload) -> ModelBudget:
        lines: list[BudgetLine] = []
        unassigned: list[UnassignedElement] = []
        classifications: dict[str, Classification] = {}

        for element in payload.elements:
            if element.source_type != "bim_3d":
                continue  # Los elementos CAD se usan para el cruce 2D/3D, no para costear.

            apu = _rule_match(element, self.catalog)
            assignment = "rule"
            if apu is None:
                result = self.classifier.classify(
                    _element_text(element), restrict_codes=self._base_codes
                )
                classifications[element.element_id] = result
                if result.code is None:
                    unassigned.append(
                        UnassignedElement(
                            element_id=element.element_id,
                            category=element.category,
                            family_name=element.family_name,
                            reason="sin regla de categoría y sin correspondencia en el catálogo",
                            classification=result,
                        )
                    )
                    continue
                apu = self.catalog.get(result.code)
                assignment = "ai" if result.status == "accepted" else "ai_review"

            try:
                lines.extend(self._lines_for(element, apu, assignment))
            except MissingVariable as exc:
                unassigned.append(
                    UnassignedElement(
                        element_id=element.element_id,
                        category=element.category,
                        family_name=element.family_name,
                        reason=f"{apu.code}: {exc}",
                        classification=classifications.get(element.element_id),
                    )
                )

        total = money(sum((line.subtotal_pen for line in lines), Decimal("0")))
        return ModelBudget(
            project_id=payload.project_id,
            version=payload.version,
            lines=lines,
            unassigned=unassigned,
            element_classifications=classifications,
            total_cost_pen=total,
        )

    def _lines_for(self, element: Element, apu: APU, assignment: str) -> list[BudgetLine]:
        variables = element_variables(element)
        assert apu.quantity_formula  # garantizado por base_apus()
        out = [
            self._line(element, apu, apu.quantity_formula, variables, "modeled", assignment, None)
        ]
        for dep in apu.ghost_dependencies:
            if not condition_holds(dep.condition, element):
                continue
            dep_apu = self.catalog.get(dep.code)
            out.append(
                self._line(
                    element, dep_apu, dep.formula, variables, "ghost", assignment, dep.assumption
                )
            )
        return out

    def _line(
        self,
        element: Element,
        apu: APU,
        formula: str,
        variables: dict[str, float],
        origin: str,
        assignment: str,
        assumption: str | None,
    ) -> BudgetLine:
        # MissingVariable se propaga: el elemento queda como no asignado, nunca se inventa.
        quantity = qty(evaluate(formula, variables))
        unit_price = apu.unit_price_pen
        return BudgetLine(
            code=apu.code,
            name=apu.name,
            unit=apu.unit,
            quantity=quantity,
            unit_price_pen=unit_price,
            subtotal_pen=money(quantity * unit_price),
            element_id=element.element_id,
            origin=origin,  # type: ignore[arg-type]
            formula=formula,
            apu_source=apu.source,
            norm_reference=apu.norm_reference,
            assignment=assignment,  # type: ignore[arg-type]
            assumption=assumption,
        )
