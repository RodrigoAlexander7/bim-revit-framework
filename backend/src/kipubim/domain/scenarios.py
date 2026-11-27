"""Escenarios what-if e Ingeniería de Valor (módulo 4).

Todo es aritmética determinista sobre el presupuesto ya calculado y los APUs del catálogo:
* **Variación de precio**: un componente (mano de obra, materiales, equipos) o el precio
  completo de una partida, o de TODAS, sube o baja un porcentaje.
* **Alternativa constructiva**: una partida se reemplaza por otra del catálogo con la misma
  unidad (mismo metrado, otro precio, otra merma, otro rendimiento).

Para cada escenario se informa costo, horas-hombre, días-cuadrilla y merma, con los
supuestos explícitos. La IA no participa.
"""

from __future__ import annotations

from decimal import Decimal

from .catalog import Catalog
from .engine import money
from .models import (
    ALL_CODES,
    APU,
    AuditResponse,
    ModelBudget,
    NoBimEstimate,
    Scenario,
    ScenarioLine,
    ScenarioResult,
)

HOURS_PER_DAY = 8.0
ZERO = Decimal("0")
# Alertas cuyo impacto representa plata que se habría perdido o pagado de más en obra.
IMPACT_ALERTS = ("ghost_item", "omission", "duplicate_element", "duplicate_charge")


class ScenarioError(ValueError):
    pass


def _price(apu: APU, scenario: Scenario | None) -> Decimal:
    if scenario is None or scenario.kind != "price_change" or scenario.change_pct is None:
        return apu.unit_price_pen
    factor = Decimal(str(1 + scenario.change_pct / 100))
    comp = scenario.component or "unit_price"
    if comp == "unit_price":
        return money(apu.unit_price_pen * factor)
    c = apu.components
    values = {"mano_obra_pen": c.mano_obra_pen, "materiales_pen": c.materiales_pen,
              "equipos_pen": c.equipos_pen}
    if sum(values.values()) == ZERO:
        # Sin desglose no se puede cambiar un componente: se informa en warnings.
        return apu.unit_price_pen
    values[comp] = values[comp] * factor
    return money(sum(values.values(), ZERO))


def _applies(code: str, scenario: Scenario) -> bool:
    return scenario.part_code in (ALL_CODES, code)


def evaluate(
    budget: ModelBudget, catalog: Catalog, scenario: Scenario, crew_size: int = 8
) -> ScenarioResult:
    if crew_size <= 0:
        raise ScenarioError("la cuadrilla debe tener al menos 1 persona")
    if scenario.part_code != ALL_CODES and scenario.part_code not in catalog.apus:
        raise ScenarioError(f"la partida {scenario.part_code} no está en el catálogo")
    warnings: list[str] = []
    alternative: APU | None = None
    if scenario.kind == "alternative":
        if scenario.part_code == ALL_CODES or not scenario.alternative_code:
            raise ScenarioError("una alternativa reemplaza una partida concreta por otra")
        alternative = catalog.get(scenario.alternative_code)
        original = catalog.get(scenario.part_code)
        if alternative.unit != original.unit:
            raise ScenarioError(
                f"{original.code} se mide en {original.unit} y {alternative.code} en "
                f"{alternative.unit}: no se puede reemplazar con el mismo metrado")
    elif scenario.change_pct is None:
        raise ScenarioError("falta el porcentaje de variación")

    quantities = budget.quantity_by_code()
    # Mismo redondeo que el motor: por línea del presupuesto, luego se suma por partida.
    before_by_code: dict[str, Decimal] = {}
    lines_by_code: dict[str, list[Decimal]] = {}
    for ln in budget.lines:
        before_by_code[ln.code] = before_by_code.get(ln.code, ZERO) + ln.subtotal_pen
        lines_by_code.setdefault(ln.code, []).append(ln.quantity)
    lines: list[ScenarioLine] = []
    total_before = total_after = ZERO
    hh_before = hh_after = 0.0
    no_breakdown: list[str] = []
    for code in sorted(quantities):
        apu = catalog.get(code)
        qty = quantities[code]
        before = before_by_code[code]
        target = apu
        price_after = apu.unit_price_pen
        if _applies(code, scenario):
            if alternative is not None:
                target, price_after = alternative, alternative.unit_price_pen
            else:
                price_after = _price(apu, scenario)
                c = apu.components
                if (scenario.component not in (None, "unit_price") and scenario.change_pct
                        and c.mano_obra_pen + c.materiales_pen + c.equipos_pen == ZERO):
                    no_breakdown.append(code)
        after = (before if price_after == apu.unit_price_pen
                 else sum((money(q * price_after) for q in lines_by_code[code]), ZERO))
        hb = float(qty) * apu.labor_hours_per_unit
        ha = float(qty) * target.labor_hours_per_unit
        total_before += before
        total_after += after
        hh_before += hb
        hh_after += ha
        if after != before or ha != hb or target is not apu:
            lines.append(ScenarioLine(
                code=code, name=apu.name, unit=apu.unit, quantity=qty,
                unit_price_before_pen=apu.unit_price_pen, unit_price_after_pen=price_after,
                subtotal_before_pen=before, subtotal_after_pen=after, delta_pen=after - before,
                labor_hours_before=round(hb, 2), labor_hours_after=round(ha, 2),
                waste_quantity_before=round(float(qty) * apu.waste_factor_pct / 100, 4),
                waste_quantity_after=round(float(qty) * target.waste_factor_pct / 100, 4),
                replaced_by=target.code if target is not apu else None,
            ))
    if no_breakdown:
        warnings.append("Sin desglose de componentes en el catálogo (se mantuvo el precio): "
                        + ", ".join(no_breakdown))
    if scenario.part_code != ALL_CODES and scenario.part_code not in quantities:
        warnings.append(f"La partida {scenario.part_code} no aparece en el presupuesto "
                        f"{budget.version}; el escenario no cambia nada.")
    delta = total_after - total_before
    crew_hours = crew_size * HOURS_PER_DAY
    return ScenarioResult(
        scenario=scenario,
        project_id=budget.project_id,
        version=budget.version,
        total_before_pen=total_before,
        total_after_pen=total_after,
        delta_pen=delta,
        delta_pct=round(float(delta / total_before * 100), 2) if total_before else None,
        labor_hours_before=round(hh_before, 2),
        labor_hours_after=round(hh_after, 2),
        crew_days_before=round(hh_before / crew_hours, 1),
        crew_days_after=round(hh_after / crew_hours, 1),
        lines=lines,
        warnings=warnings,
        assumptions=[
            "Metrados del presupuesto calculado por el motor (mismo modelo, misma versión).",
            "Precios y rendimientos del catálogo de APUs; la merma ya está dentro de los insumos.",
            f"Días-cuadrilla = horas-hombre ÷ ({crew_size} personas × {HOURS_PER_DAY:g} h/día) "
            "(supuesto editable).",
            *([f"Supuesto del escenario: {scenario.assumption}"] if scenario.assumption else []),
            *([f"Fuente: {scenario.source}"] if scenario.source else []),
        ],
    )


def no_bim_estimate(audit: AuditResponse, rework_factor: float | None) -> NoBimEstimate:
    """Cuánto costaría corregir en obra lo que la auditoría detectó en el escritorio."""
    counted = [a for a in audit.alerts if a.type in IMPACT_ALERTS and a.estimated_impact_pen]
    impact = money(sum((a.estimated_impact_pen for a in counted), ZERO))
    field_cost = savings = None
    if rework_factor is not None:
        if rework_factor < 1:
            raise ScenarioError("el factor de recargo en obra debe ser ≥ 1")
        field_cost = money(impact * Decimal(str(rework_factor)))
        savings = field_cost - impact
    return NoBimEstimate(
        project_id=audit.project_id,
        version=audit.version,
        detected_impact_pen=impact,
        alerts_counted=len(counted),
        rework_factor=rework_factor,
        cost_in_field_pen=field_cost,
        savings_pen=savings,
        assumptions=[
            "Impacto detectado = suma del impacto estimado de partidas fantasma, omisiones y "
            "duplicidades de esta versión (motor determinista).",
            "Costo en obra = impacto × factor de recargo por corregir como adenda (supuesto del "
            "equipo, ver pestaña «Costo de no usar BIM»).",
            "Ahorro = costo en obra − impacto (lo que igual había que pagar).",
        ],
    )
