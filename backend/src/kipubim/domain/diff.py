"""Budget Diff (v1 → v2), resumen ejecutivo y tabla de contraste contra un presupuesto de control.

El resumen ejecutivo se arma con plantillas a partir de cifras ya calculadas por el motor
determinista. Si más adelante se usa un LLM para redactarlo, debe recibir estas mismas
cifras y no calcular nada.
"""

from __future__ import annotations

from collections import defaultdict
from decimal import Decimal

from .catalog import Catalog
from .engine import money
from .models import (
    Alert,
    BudgetDiff,
    CodeChange,
    ContrastRow,
    ContrastTable,
    Element,
    ElementChange,
    ModelBudget,
    PreliminaryLine,
    SyncPayload,
)

ZERO = Decimal("0")
_GEOMETRY_FIELDS = ("length_m", "height_m", "thickness_m", "area_m2", "volume_m3")


def _pct(before: Decimal, after: Decimal) -> float | None:
    if before == 0:
        return None
    return round(float((after - before) / before * 100), 2)


def _geometry_changes(a: Element, b: Element) -> dict[str, tuple[float | None, float | None]]:
    out = {}
    for field in _GEOMETRY_FIELDS:
        va, vb = getattr(a.geometry, field), getattr(b.geometry, field)
        if va != vb and not (va is not None and vb is not None and abs(va - vb) < 1e-6):
            out[field] = (va, vb)
    return out


def budget_diff(
    before_payload: SyncPayload,
    before: ModelBudget,
    after_payload: SyncPayload,
    after: ModelBudget,
    catalog: Catalog,
) -> BudgetDiff:
    elems_a = {e.element_id: e for e in before_payload.elements if e.source_type == "bim_3d"}
    elems_b = {e.element_id: e for e in after_payload.elements if e.source_type == "bim_3d"}
    cost_a, cost_b = before.subtotal_by_element(), after.subtotal_by_element()

    changes: list[ElementChange] = []
    for eid in sorted(elems_a.keys() | elems_b.keys()):
        a, b = elems_a.get(eid), elems_b.get(eid)
        ca, cb = cost_a.get(eid, ZERO), cost_b.get(eid, ZERO)
        ref = b or a
        assert ref is not None
        if a is None:
            status, geo = "added", {}
        elif b is None:
            status, geo = "removed", {}
        else:
            geo = _geometry_changes(a, b)
            if not geo and ca == cb and a.family_name == b.family_name and a.material == b.material:
                continue
            status = "modified"
        changes.append(
            ElementChange(
                element_id=eid,
                status=status,  # type: ignore[arg-type]
                category=ref.category,
                family_name=ref.family_name,
                level=ref.level,
                geometry_changes=geo,
                cost_before_pen=ca,
                cost_after_pen=cb,
                delta_pen=cb - ca,
            )
        )
    changes.sort(key=lambda c: abs(c.delta_pen), reverse=True)

    qa, qb = before.quantity_by_code(), after.quantity_by_code()
    sa, sb = before.subtotal_by_code(), after.subtotal_by_code()
    code_changes = []
    for code in sorted(qa.keys() | qb.keys()):
        if qa.get(code, ZERO) == qb.get(code, ZERO) and sa.get(code, ZERO) == sb.get(code, ZERO):
            continue
        apu = catalog.get(code)
        code_changes.append(
            CodeChange(
                code=code,
                name=apu.name,
                unit=apu.unit,
                quantity_before=qa.get(code, ZERO),
                quantity_after=qb.get(code, ZERO),
                subtotal_before_pen=sa.get(code, ZERO),
                subtotal_after_pen=sb.get(code, ZERO),
                delta_pen=sb.get(code, ZERO) - sa.get(code, ZERO),
            )
        )
    code_changes.sort(key=lambda c: abs(c.delta_pen), reverse=True)

    delta = after.total_cost_pen - before.total_cost_pen
    diff = BudgetDiff(
        project_id=after.project_id,
        from_version=before.version,
        to_version=after.version,
        total_before_pen=before.total_cost_pen,
        total_after_pen=after.total_cost_pen,
        delta_pen=delta,
        delta_pct=_pct(before.total_cost_pen, after.total_cost_pen),
        element_changes=changes,
        code_changes=code_changes,
        executive_summary="",
    )
    diff.executive_summary = diff_summary(diff)
    return diff


_STATUS_TXT = {"added": "nuevo", "removed": "eliminado", "modified": "modificado"}

# Nombre de cada tipo de alerta en los textos para personas (informes, resúmenes).
ALERT_LABELS = {
    "duplicate_element": "elemento duplicado en el modelo",
    "duplicate_charge": "partida cobrada dos veces en el Excel",
    "quantity_mismatch": "desfase de metrado Excel vs. modelo",
    "ghost_item": "partida fantasma omitida",
    "omission": "partida omitida en el Excel",
    "unsupported_item": "partida del Excel sin respaldo en el modelo",
    "unit_mismatch": "unidad incorrecta frente al catálogo",
    "price_mismatch": "precio unitario atípico frente al catálogo",
    "arithmetic_error": "error aritmético en parcial declarado",
    "mismatch_2d3d": "desfase entre plano 2D y modelo 3D",
    "missing_in_3d": "elemento del plano que no está en el modelo",
    "missing_in_2d": "elemento del modelo que no está en el plano",
    "classification_review": "clasificación que requiere revisión",
}
_FIELD_TXT = {
    "length_m": ("longitud", "m"), "height_m": ("altura", "m"), "thickness_m": ("espesor", "m"),
    "area_m2": ("área", "m2"), "volume_m3": ("volumen", "m3"),
}


def _signed_pen(value: Decimal) -> str:
    sign = "+" if value >= 0 else "−"
    return f"{sign}S/ {abs(value):,.2f}"


def diff_summary(diff: BudgetDiff, top: int = 3) -> str:
    if diff.delta_pen == 0 and not diff.element_changes:
        return f"Sin cambios de costo entre {diff.from_version} y {diff.to_version}."
    verb = "subió" if diff.delta_pen > 0 else "bajó"
    pct = f" ({diff.delta_pct:+.1f} %)" if diff.delta_pct is not None else ""
    parts = [
        f"El presupuesto {verb} S/ {abs(diff.delta_pen):,.2f}{pct} de {diff.from_version} a "
        f"{diff.to_version}: {len(diff.element_changes)} elemento(s) con cambios."
    ]
    for ch in diff.element_changes[:top]:
        detail = ""
        if ch.geometry_changes:
            field, (va, vb) = next(iter(ch.geometry_changes.items()))
            name, unit = _FIELD_TXT.get(field, (field, ""))
            if va is not None and vb is not None:
                detail = f", {name} {va:.2f} → {vb:.2f} {unit}"
        parts.append(
            f"#{ch.element_id} {ch.category} {ch.level or ''} ({_STATUS_TXT[ch.status]}{detail}): "
            f"{_signed_pen(ch.delta_pen)}."
        )
    return " ".join(p.replace("  ", " ") for p in parts)


def audit_summary(budget: ModelBudget, alerts: list[Alert], diff: BudgetDiff | None) -> str:
    by_type: dict[str, int] = defaultdict(int)
    impact = ZERO
    for a in alerts:
        by_type[a.type] += 1
        if a.type in ("ghost_item", "omission", "duplicate_element", "duplicate_charge"):
            impact += a.estimated_impact_pen or ZERO
    review = sum(1 for a in alerts if a.requires_engineer_review)
    text = (
        f"Presupuesto {budget.version}: S/ {budget.total_cost_pen:,.2f} calculado con "
        f"{len(budget.lines)} líneas trazables. {len(alerts)} alertas"
    )
    if by_type:
        text += " (" + "; ".join(
            f"{n} {ALERT_LABELS.get(t, t)}"
            for t, n in sorted(by_type.items(), key=lambda kv: (-kv[1], kv[0]))) + ")"
    text += f"; impacto estimado por omisiones y duplicidades: S/ {money(impact):,.2f}."
    if review:
        text += f" {review} requieren revisión del ingeniero."
    if diff is not None:
        text += " " + diff.executive_summary
    return text


def contrast_table(
    budget: ModelBudget,
    control: list[PreliminaryLine],
    catalog: Catalog,
    tolerance_pct: float = 2.0,
) -> ContrastTable:
    """Compara KipuBIM contra un presupuesto manual de control (Excel/S10) partida por partida."""
    qty, sub = budget.quantity_by_code(), budget.subtotal_by_code()
    control_qty: dict[str, Decimal] = defaultdict(lambda: ZERO)
    control_sub: dict[str, Decimal] = defaultdict(lambda: ZERO)
    unmatched: list[PreliminaryLine] = []
    for line in control:
        c = line.classification
        if c.status not in ("accepted", "confirmed") or c.code is None:
            unmatched.append(line)
            continue
        q = line.quantity or ZERO
        control_qty[c.code] += q
        if line.unit_price_pen is not None:
            control_sub[c.code] += money(q * line.unit_price_pen)

    rows = []
    for code in sorted(qty.keys() | control_qty.keys()):
        apu = catalog.get(code)
        kq, ks = qty.get(code, ZERO), sub.get(code, ZERO)
        cq = control_qty.get(code)
        cs = control_sub.get(code)
        q_pct = _pct(cq, kq) if cq else None
        s_pct = _pct(cs, ks) if cs else None
        within = None
        if q_pct is not None:
            within = abs(q_pct) <= tolerance_pct and (s_pct is None or abs(s_pct) <= tolerance_pct)
        rows.append(
            ContrastRow(
                code=code,
                name=apu.name,
                unit=apu.unit,
                kipubim_quantity=kq,
                control_quantity=cq,
                kipubim_subtotal_pen=ks,
                control_subtotal_pen=cs,
                quantity_diff_pct=q_pct,
                subtotal_diff_pct=s_pct,
                within_tolerance=within,
            )
        )
    control_total = money(sum(control_sub.values(), ZERO))
    return ContrastTable(
        project_id=budget.project_id,
        version=budget.version,
        tolerance_pct=tolerance_pct,
        rows=rows,
        kipubim_total_pen=budget.total_cost_pen,
        control_total_pen=control_total,
        total_diff_pct=_pct(control_total, budget.total_cost_pen),
        unmatched_control_rows=unmatched,
        assumptions=[
            f"Catálogo de APUs: {catalog.source_file}.",
            "Metrados del modelo calculados con las fórmulas del catálogo sobre la geometría exportada de Revit.",
            "Partidas fantasma (encofrado, acero por cuantía, tarrajeo, etc.) inferidas con las reglas y supuestos declarados en cada APU.",
            "Las mermas están incluidas en los insumos de cada APU; no se aplican de nuevo sobre el metrado.",
            f"Tolerancia de coincidencia: ±{tolerance_pct} % en metrado y parcial.",
            "Resultado académico y experimental: requiere verificación y firma de un profesional competente.",
        ],
    )
