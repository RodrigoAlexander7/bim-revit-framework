"""Fases constructivas, pie de presupuesto peruano y flujo de caja (Curva S).

Módulo puro de dominio: usa ``Decimal`` (``ROUND_HALF_UP``) para que los totales y el
flujo semanal sean exactos y auditables.
"""

from __future__ import annotations

import unicodedata
from collections import defaultdict
from decimal import ROUND_HALF_UP, Decimal

from pydantic import BaseModel, Field

from .models import BudgetLine, ModelBudget

PEN_STEP = Decimal("0.01")
QTY_STEP = Decimal("0.0001")

PHASE_META: dict[str, tuple[str, str]] = {
    "F1": ("Fase 1 · Estructuras", "#0f3d4c"),
    "F2": ("Fase 2 · Albañilería y Vanos", "#0d9488"),
    "F3": ("Fase 3 · Instalaciones (SAN/ELE)", "#2563eb"),
    "F4": ("Fase 4 · Acabados y Pintura", "#d97706"),
}

_F1_KEYWORDS = (
    "concreto",
    "columna",
    "viga",
    "losa",
    "acero",
    "encofrado",
    "cimentaci",
    "excavaci",
)
_F2_CODES = ("ARQ-001", "ARQ-009", "ARQ-010", "OE.3.1", "OE.3.5", "OE.3.6")
_F2_KEYWORDS = ("muro", "ladrillo", "puerta", "ventana")
_F3_KEYWORDS = (
    "tuber",
    "desag",
    "inodoro",
    "lavatorio",
    "ducha",
    "alumbrado",
    "tomacorriente",
    "tablero",
    "luminaria",
    "comunicacion",
)
_F4_KEYWORDS = (
    "tarrajeo",
    "pintura",
    "piso",
    "ceramico",
    "porcelanato",
    "contrazocalo",
    "impermeabiliz",
    "cielorraso",
    "revoque",
)


def _money(value: Decimal) -> Decimal:
    return value.quantize(PEN_STEP, rounding=ROUND_HALF_UP)


def _norm(text: str) -> str:
    stripped = "".join(
        ch for ch in unicodedata.normalize("NFKD", text.lower()) if not unicodedata.combining(ch)
    )
    return stripped.replace("ñ", "n")


class PhaseScheduleItem(BaseModel):
    phase_id: str
    name: str
    start_week: int = Field(ge=1, le=200)
    duration_weeks: int = Field(ge=1, le=104)
    color: str = "#0d9488"


class BudgetTotals(BaseModel):
    direct_cost_pen: Decimal
    gg_pct: float = 10.0
    gg_pen: Decimal
    utility_pct: float = 8.0
    utility_pen: Decimal
    subtotal_pen: Decimal
    igv_pct: float = 18.0
    igv_pen: Decimal
    total_pen: Decimal


def compute_totals(
    direct_cost: Decimal,
    gg_pct: float = 10.0,
    utility_pct: float = 8.0,
    igv_pct: float = 18.0,
) -> BudgetTotals:
    """Pie de presupuesto peruano con aritmética exacta en ``Decimal``."""
    direct = _money(Decimal(direct_cost))
    gg = _money(direct * Decimal(str(gg_pct)) / Decimal("100"))
    utility = _money(direct * Decimal(str(utility_pct)) / Decimal("100"))
    subtotal = _money(direct + gg + utility)
    igv = _money(subtotal * Decimal(str(igv_pct)) / Decimal("100"))
    total = _money(subtotal + igv)
    return BudgetTotals(
        direct_cost_pen=direct,
        gg_pct=gg_pct,
        gg_pen=gg,
        utility_pct=utility_pct,
        utility_pen=utility,
        subtotal_pen=subtotal,
        igv_pct=igv_pct,
        igv_pen=igv,
        total_pen=total,
    )


def classify_phase(code: str, name: str) -> tuple[str, str, str]:
    """Clasifica una partida en una de las 4 fases constructivas ``(phase_id, name, color)``."""
    code_u = (code or "").strip().upper()
    name_n = _norm(name or "")

    # 1. Reglas explícitas por código del catálogo / Norma Técnica (OE.*)
    if code_u.startswith(("EST", "OE.2")):
        return ("F1", *PHASE_META["F1"])
    if code_u.startswith(("SAN", "ELE", "OE.4", "OE.5")):
        return ("F3", *PHASE_META["F3"])
    if code_u.startswith(_F2_CODES):
        return ("F2", *PHASE_META["F2"])
    if code_u.startswith(("ARQ-", "OE.3")):
        return ("F4", *PHASE_META["F4"])

    # 2. Reglas por descripción (para códigos personalizados o sin prefijo estándar)
    if any(k in name_n for k in _F4_KEYWORDS):
        return ("F4", *PHASE_META["F4"])
    if any(k in name_n for k in _F3_KEYWORDS):
        return ("F3", *PHASE_META["F3"])
    if any(k in name_n for k in _F1_KEYWORDS):
        return ("F1", *PHASE_META["F1"])
    if any(k in name_n for k in _F2_KEYWORDS):
        return ("F2", *PHASE_META["F2"])
    return ("F4", *PHASE_META["F4"])


def default_schedule() -> list[PhaseScheduleItem]:
    """Cronograma base de 4 fases superpuestas (14 semanas)."""
    return [
        PhaseScheduleItem(
            phase_id="F1",
            name=PHASE_META["F1"][0],
            start_week=1,
            duration_weeks=6,
            color=PHASE_META["F1"][1],
        ),
        PhaseScheduleItem(
            phase_id="F2",
            name=PHASE_META["F2"][0],
            start_week=5,
            duration_weeks=5,
            color=PHASE_META["F2"][1],
        ),
        PhaseScheduleItem(
            phase_id="F3",
            name=PHASE_META["F3"][0],
            start_week=7,
            duration_weeks=5,
            color=PHASE_META["F3"][1],
        ),
        PhaseScheduleItem(
            phase_id="F4",
            name=PHASE_META["F4"][0],
            start_week=10,
            duration_weeks=5,
            color=PHASE_META["F4"][1],
        ),
    ]


class PhaseBudget(BaseModel):
    phase_id: str
    name: str
    color: str
    start_week: int
    duration_weeks: int
    totals: BudgetTotals
    part_count: int
    lines_count: int
    element_ids: list[str]
    part_codes: list[str]
    top_items: list[dict]


class CashflowWeek(BaseModel):
    week: int
    weekly_direct_pen: Decimal
    weekly_total_pen: Decimal
    cumulative_total_pen: Decimal
    cumulative_pct: float
    active_phases: list[str]


class PhasesReport(BaseModel):
    project_id: str
    version: str
    totals: BudgetTotals
    total_weeks: int
    phases: list[PhaseBudget]
    cashflow: list[CashflowWeek]


def _distribute_even(amount: Decimal, weeks: int) -> list[Decimal]:
    """Distribuye un monto exacto en ``weeks`` cuotas absorbiendo centavos en la última semana."""
    if weeks <= 0:
        return []
    if amount == 0:
        return [Decimal("0.00")] * weeks
    base = _money(amount / Decimal(weeks))
    slices = [base] * weeks
    diff = _money(amount - sum(slices, Decimal("0.00")))
    slices[-1] = _money(slices[-1] + diff)
    return slices


def build_phases_report(
    budget: ModelBudget,
    schedule: list[PhaseScheduleItem] | None = None,
    gg_pct: float = 10.0,
    utility_pct: float = 8.0,
    igv_pct: float = 18.0,
) -> PhasesReport:
    """Agrupa el presupuesto por fases constructivas y genera el flujo de caja semanal."""
    defaults = {item.phase_id: item for item in default_schedule()}
    if schedule:
        sched_map: dict[str, PhaseScheduleItem] = {}
        for item in schedule:
            sched_map[item.phase_id] = item
        for pid, item in defaults.items():
            sched_map.setdefault(pid, item)
        ordered_schedule = list(sched_map.values())
    else:
        ordered_schedule = list(defaults.values())

    lines_by_phase: dict[str, list[BudgetLine]] = defaultdict(list)
    for line in budget.lines:
        pid, _, _ = classify_phase(line.code, line.name)
        lines_by_phase[pid].append(line)

    phases: list[PhaseBudget] = []
    for item in ordered_schedule:
        plines = lines_by_phase.get(item.phase_id, [])
        direct = _money(sum((l.subtotal_pen for l in plines), Decimal("0.00")))
        ptotals = compute_totals(direct, gg_pct=gg_pct, utility_pct=utility_pct, igv_pct=igv_pct)

        by_code: dict[str, dict] = {}
        seen_elements: list[str] = []
        seen_el_set: set[str] = set()
        for l in plines:
            if l.element_id not in seen_el_set:
                seen_el_set.add(l.element_id)
                seen_elements.append(l.element_id)
            entry = by_code.get(l.code)
            if entry is None:
                by_code[l.code] = {
                    "code": l.code,
                    "name": l.name,
                    "unit": l.unit,
                    "quantity": l.quantity,
                    "subtotal_pen": l.subtotal_pen,
                }
            else:
                entry["quantity"] += l.quantity
                entry["subtotal_pen"] += l.subtotal_pen

        sorted_items = sorted(by_code.values(), key=lambda x: x["subtotal_pen"], reverse=True)
        top_items = [
            {
                "code": it["code"],
                "name": it["name"],
                "unit": it["unit"],
                "quantity": float(it["quantity"].quantize(QTY_STEP, rounding=ROUND_HALF_UP)),
                "subtotal_pen": float(_money(it["subtotal_pen"])),
            }
            for it in sorted_items[:5]
        ]

        phases.append(
            PhaseBudget(
                phase_id=item.phase_id,
                name=item.name,
                color=item.color,
                start_week=item.start_week,
                duration_weeks=item.duration_weeks,
                totals=ptotals,
                part_count=len(by_code),
                lines_count=len(plines),
                element_ids=seen_elements,
                part_codes=sorted(by_code.keys()),
                top_items=top_items,
            )
        )

    overall_direct = _money(sum((p.totals.direct_cost_pen for p in phases), Decimal("0.00")))
    overall_totals = compute_totals(
        overall_direct, gg_pct=gg_pct, utility_pct=utility_pct, igv_pct=igv_pct
    )
    total_weeks = max((p.start_week + p.duration_weeks - 1 for p in phases), default=1)

    weekly_direct: dict[int, Decimal] = {w: Decimal("0.00") for w in range(1, total_weeks + 1)}
    weekly_total: dict[int, Decimal] = {w: Decimal("0.00") for w in range(1, total_weeks + 1)}
    weekly_active: dict[int, list[str]] = {w: [] for w in range(1, total_weeks + 1)}

    for phase in phases:
        d_slices = _distribute_even(phase.totals.direct_cost_pen, phase.duration_weeks)
        t_slices = _distribute_even(phase.totals.total_pen, phase.duration_weeks)
        for offset in range(phase.duration_weeks):
            w = phase.start_week + offset
            weekly_direct[w] = _money(weekly_direct[w] + d_slices[offset])
            weekly_total[w] = _money(weekly_total[w] + t_slices[offset])
            if phase.phase_id not in weekly_active[w]:
                weekly_active[w].append(phase.phase_id)

    # Ajustar cualquier diferencia de redondeo entre la suma de fases y el total consolidado
    sum_weekly_total = _money(sum(weekly_total.values(), Decimal("0.00")))
    total_residual = _money(overall_totals.total_pen - sum_weekly_total)
    if total_residual != 0:
        nonzero_weeks = [w for w in range(total_weeks, 0, -1) if weekly_total[w] > 0]
        target_w = nonzero_weeks[0] if nonzero_weeks else total_weeks
        weekly_total[target_w] = _money(weekly_total[target_w] + total_residual)

    cashflow: list[CashflowWeek] = []
    cumulative = Decimal("0.00")
    grand_total = overall_totals.total_pen
    for w in range(1, total_weeks + 1):
        cumulative = _money(cumulative + weekly_total[w])
        pct = (
            round(float(cumulative / grand_total * Decimal("100")), 2)
            if grand_total > 0
            else 0.0
        )
        cashflow.append(
            CashflowWeek(
                week=w,
                weekly_direct_pen=weekly_direct[w],
                weekly_total_pen=weekly_total[w],
                cumulative_total_pen=cumulative,
                cumulative_pct=min(100.0, pct),
                active_phases=weekly_active[w],
            )
        )

    return PhasesReport(
        project_id=budget.project_id,
        version=budget.version,
        totals=overall_totals,
        total_weeks=total_weeks,
        phases=phases,
        cashflow=cashflow,
    )
