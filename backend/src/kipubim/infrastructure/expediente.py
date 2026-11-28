"""Generador de Expediente Técnico en Excel (.xlsx con fórmulas vivas) y PDF (vía Typst).

Inspirado en la estructura peruana de ``Plantilla_Costos_Presupuesto_BIM.xlsx`` y la
Norma Técnica de Metrados para Obras de Edificación (R.D. N.° 073-2010/VIVIENDA).
"""

from __future__ import annotations

import io
from collections import defaultdict
from datetime import date
from decimal import ROUND_HALF_UP, Decimal

import typst
from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

from ..domain.models import AuditResponse, BudgetLine, ModelBudget
from ..domain.phases import PhasesReport
from ..domain.risk import RiskReport
from .norma_rag import NormChunk

PEN_STEP = Decimal("0.01")

# Paleta corporativa KipuBIM (navy + teal)
_NAVY = "0F3D4C"
_TEAL = "0D9488"
_SLATE_DARK = "1E293B"
_SLATE_MUTED = "475569"
_TINT_TEAL = "F0FDFA"
_TINT_GRAY = "F8FAFC"
_TINT_AMBER = "FFFBEB"
_TINT_RED = "FEF2F2"
_BORDER_GRAY = "CBD5E1"

_THIN_SIDE = Side(style="thin", color=_BORDER_GRAY)
_DOUBLE_BOTTOM = Side(style="double", color=_NAVY)
_MED_NAVY = Side(style="medium", color=_NAVY)

_BORDER_CELL = Border(left=_THIN_SIDE, right=_THIN_SIDE, top=_THIN_SIDE, bottom=_THIN_SIDE)
_BORDER_TOTAL = Border(top=_THIN_SIDE, bottom=_DOUBLE_BOTTOM, left=_THIN_SIDE, right=_THIN_SIDE)

_FMT_PEN = '"S/ "#,##0.00'
_FMT_QTY = "#,##0.00"
_FMT_PCT = "0.0%"

_SPECIALTY_ORDER = ("EST", "ARQ", "SAN", "ELE", "OTROS")
_SPECIALTY_LABELS = {
    "EST": "Estructuras (EST / OE.2)",
    "ARQ": "Arquitectura y Acabados (ARQ / OE.3)",
    "SAN": "Instalaciones Sanitarias (SAN / OE.4)",
    "ELE": "Instalaciones Eléctricas y Comunicaciones (ELE / OE.5)",
    "OTROS": "Otras Partidas",
}

_DEFAULT_SUNK_COSTS: tuple[tuple[str, str, float, str], ...] = (
    ("Estudio de mecánica de suelos (referencial)", "Laboratorio geotécnico", 4500.0, "Pagado"),
    ("Levantamiento topográfico (referencial)", "Topógrafo", 2800.0, "Pagado"),
    ("Proyecto y expediente técnico (referencial)", "Estudio de proyectos", 38000.0, "Pagado"),
    ("Licencia de edificación y trámites municipales (referencial)", "Municipalidad", 7200.0, "Pagado"),
    ("Depósito por reserva de equipos (referencial)", "Proveedor de equipos", 5000.0, "Por pagar"),
)


def _money(value: Decimal) -> Decimal:
    return value.quantize(PEN_STEP, rounding=ROUND_HALF_UP)


def _specialty_of(code: str) -> str:
    u = (code or "").strip().upper()
    if u.startswith(("EST", "OE.2")):
        return "EST"
    if u.startswith(("ARQ", "OE.3")):
        return "ARQ"
    if u.startswith(("SAN", "OE.4")):
        return "SAN"
    if u.startswith(("ELE", "OE.5")):
        return "ELE"
    return "OTROS"


def _aggregate_partidas(lines: list[BudgetLine]) -> dict[str, list[dict]]:
    grouped: dict[str, dict[str, dict]] = defaultdict(dict)
    for line in lines:
        spec = _specialty_of(line.code)
        bucket = grouped[spec]
        entry = bucket.get(line.code)
        if entry is None:
            bucket[line.code] = {
                "code": line.code,
                "name": line.name,
                "unit": line.unit,
                "quantity": line.quantity,
                "unit_price_pen": line.unit_price_pen,
                "subtotal_pen": line.subtotal_pen,
                "norm_reference": line.norm_reference or "",
            }
        else:
            entry["quantity"] += line.quantity
            entry["subtotal_pen"] += line.subtotal_pen

    out: dict[str, list[dict]] = {}
    for spec in _SPECIALTY_ORDER:
        if spec in grouped:
            out[spec] = sorted(grouped[spec].values(), key=lambda x: x["code"])
    return out


def _style_banner(ws, max_col: int, title: str, subtitle: str) -> None:
    ws.merge_cells(start_row=1, start_column=1, end_row=1, end_column=max_col)
    ws.merge_cells(start_row=2, start_column=1, end_row=2, end_column=max_col)
    c1 = ws.cell(1, 1, title)
    c1.font = Font(name="Calibri", size=14, bold=True, color="FFFFFF")
    c1.fill = PatternFill("solid", fgColor=_NAVY)
    c1.alignment = Alignment(horizontal="left", vertical="center", indent=1)
    ws.row_dimensions[1].height = 28

    c2 = ws.cell(2, 1, subtitle)
    c2.font = Font(name="Calibri", size=10, italic=True, color="FFFFFF")
    c2.fill = PatternFill("solid", fgColor=_TEAL)
    c2.alignment = Alignment(horizontal="left", vertical="center", indent=1)
    ws.row_dimensions[2].height = 20


def _style_table_header(ws, row: int, headers: list[str]) -> None:
    fill = PatternFill("solid", fgColor=_NAVY)
    font = Font(name="Calibri", size=10, bold=True, color="FFFFFF")
    ws.row_dimensions[row].height = 22
    for col, text in enumerate(headers, start=1):
        cell = ws.cell(row, col, text)
        cell.fill = fill
        cell.font = font
        cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        cell.border = _BORDER_CELL


def _set_col_widths(ws, widths: list[float]) -> None:
    for idx, width in enumerate(widths, start=1):
        ws.column_dimensions[get_column_letter(idx)].width = width


# --------------------------------------------------------------------------- #
# 1. Generador Excel (.xlsx) con fórmulas vivas
# --------------------------------------------------------------------------- #


def build_expediente_xlsx(
    project_name: str,
    project_id: str,
    budget: ModelBudget,
    phases: PhasesReport,
    audit: AuditResponse,
    risk: RiskReport | None = None,
) -> bytes:
    """Genera un libro Excel de Expediente Técnico (5 hojas, fórmulas nativas de Excel)."""
    wb = Workbook()
    today_str = date.today().isoformat()

    ws_res = wb.active
    ws_res.title = "Resumen_Expediente"
    ws_pres = wb.create_sheet("Presupuesto_Base")
    ws_met = wb.create_sheet("Planilla_Metrados")
    ws_fas = wb.create_sheet("Fases_FlujoCaja")
    ws_aud = wb.create_sheet("Auditoria_Riesgos")

    # -- Hoja 2: Presupuesto_Base (se construye primero para enlazar su fila total) -- #
    _style_banner(
        ws_pres,
        7,
        f"PRESUPUESTO BASE POR ESPECIALIDAD — {project_name}",
        f"Proyecto: {project_id} · Versión: {budget.version} · Norma Técnica R.D. N.° 073-2010/VIVIENDA",
    )
    _style_table_header(
        ws_pres,
        4,
        [
            "Código",
            "Descripción de Partida",
            "Unidad",
            "Metrado",
            "P.U. (S/)",
            "Parcial (S/)",
            "Referencia Normativa",
        ],
    )
    ws_pres.freeze_panes = "A5"

    by_spec = _aggregate_partidas(budget.lines)
    row = 5
    subtotal_rows: list[int] = []

    font_spec = Font(name="Calibri", size=10, bold=True, color=_NAVY)
    fill_spec = PatternFill("solid", fgColor=_TINT_TEAL)
    font_norm = Font(name="Calibri", size=10, color=_SLATE_DARK)
    font_sub = Font(name="Calibri", size=10, bold=True, color=_SLATE_DARK)
    fill_sub = PatternFill("solid", fgColor=_TINT_GRAY)

    for spec, items in by_spec.items():
        ws_pres.merge_cells(start_row=row, start_column=1, end_row=row, end_column=7)
        c = ws_pres.cell(row, 1, _SPECIALTY_LABELS.get(spec, spec))
        c.font = font_spec
        c.fill = fill_spec
        c.alignment = Alignment(horizontal="left", vertical="center", indent=1)
        ws_pres.row_dimensions[row].height = 20
        row += 1

        start_row = row
        for it in items:
            ws_pres.cell(row, 1, it["code"]).alignment = Alignment(horizontal="center")
            ws_pres.cell(row, 2, it["name"])
            ws_pres.cell(row, 3, it["unit"]).alignment = Alignment(horizontal="center")
            c_qty = ws_pres.cell(row, 4, float(it["quantity"]))
            c_qty.number_format = _FMT_QTY
            c_pu = ws_pres.cell(row, 5, float(it["unit_price_pen"]))
            c_pu.number_format = _FMT_PEN
            c_sub = ws_pres.cell(row, 6, f"=ROUND(D{row}*E{row},2)")
            c_sub.number_format = _FMT_PEN
            ws_pres.cell(row, 7, it["norm_reference"])
            for col in range(1, 8):
                cell = ws_pres.cell(row, col)
                cell.font = font_norm
                cell.border = _BORDER_CELL
            row += 1

        end_row = row - 1
        ws_pres.cell(row, 2, f"Subtotal {_SPECIALTY_LABELS.get(spec, spec)}")
        c_st = ws_pres.cell(row, 6, f"=SUM(F{start_row}:F{end_row})")
        c_st.number_format = _FMT_PEN
        for col in range(1, 8):
            cell = ws_pres.cell(row, col)
            cell.font = font_sub
            cell.fill = fill_sub
            cell.border = _BORDER_CELL
        subtotal_rows.append(row)
        row += 1

    grand_total_row = row
    ws_pres.cell(grand_total_row, 2, "COSTO DIRECTO TOTAL (S/)")
    if subtotal_rows:
        sum_expr = "+".join(f"F{r}" for r in subtotal_rows)
        c_gt = ws_pres.cell(grand_total_row, 6, f"={sum_expr}")
    else:
        c_gt = ws_pres.cell(grand_total_row, 6, 0.0)
    c_gt.number_format = _FMT_PEN
    for col in range(1, 8):
        cell = ws_pres.cell(grand_total_row, col)
        cell.font = Font(name="Calibri", size=11, bold=True, color="FFFFFF")
        cell.fill = PatternFill("solid", fgColor=_NAVY)
        cell.border = _BORDER_TOTAL
    ws_pres.row_dimensions[grand_total_row].height = 24
    _set_col_widths(ws_pres, [14, 44, 10, 14, 15, 18, 42])

    # -- Hoja 1: Resumen_Expediente -- #
    _style_banner(
        ws_res,
        6,
        f"EXPEDIENTE TÉCNICO DE PRESUPUESTO BIM 5D — {project_name}",
        f"KipuBIM 5D · R.D. N.° 073-2010/VIVIENDA · Generado: {today_str}",
    )

    meta_rows = [
        ("Proyecto", project_name, "Código de proyecto", project_id),
        ("Versión BIM", budget.version, "Fecha de emisión", today_str),
        ("Plazo estimado", f"{phases.total_weeks} semanas", "Alertas auditoría", len(audit.alerts)),
        (
            "Región / Tipo cambio",
            f"{risk.region_label} · TC S/ {risk.usd_pen_rate:.3f}" if risk else "Arequipa (Base)",
            "Líneas de metrado",
            len(budget.lines),
        ),
    ]
    for idx, (k1, v1, k2, v2) in enumerate(meta_rows, start=4):
        ws_res.cell(idx, 1, k1).font = Font(name="Calibri", size=10, bold=True, color=_NAVY)
        ws_res.cell(idx, 2, v1).font = font_norm
        ws_res.cell(idx, 4, k2).font = Font(name="Calibri", size=10, bold=True, color=_NAVY)
        ws_res.cell(idx, 5, v2).font = font_norm
        for c in (1, 2, 4, 5):
            ws_res.cell(idx, c).fill = PatternFill("solid", fgColor=_TINT_GRAY)
            ws_res.cell(idx, c).border = _BORDER_CELL

    # Pie de presupuesto con fórmulas Excel
    sec1_row = 9
    ws_res.merge_cells(start_row=sec1_row, start_column=1, end_row=sec1_row, end_column=6)
    s1 = ws_res.cell(sec1_row, 1, "1. PIE DE PRESUPUESTO DE OBRA (FÓRMULAS ENLAZADAS)")
    s1.font = Font(name="Calibri", size=11, bold=True, color=_NAVY)
    s1.fill = PatternFill("solid", fgColor=_TINT_TEAL)

    _style_table_header(
        ws_res,
        10,
        ["Ítem", "Concepto", "Monto (S/)", "Tasa / %", "% del Total", "Observación"],
    )

    t = phases.totals
    r_cd = 11
    r_gg = 12
    r_ut = 13
    r_sub = 14
    r_igv = 15
    r_tot = 16
    r_cont = 17
    r_p80 = 18

    pie_rows = [
        (r_cd, "1.1", "Costo Directo Variable (Partidas)", f"=Presupuesto_Base!F{grand_total_row}", None, f"=IF($C${r_tot}=0,0,C{r_cd}/$C${r_tot})", "Suma directa desde Presupuesto_Base"),
        (r_gg, "1.2", "Gastos Generales", f"=ROUND(C{r_cd}*D{r_gg},2)", t.gg_pct / 100.0, f"=IF($C${r_tot}=0,0,C{r_gg}/$C${r_tot})", "Porcentaje editable sobre Costo Directo"),
        (r_ut, "1.3", "Utilidad", f"=ROUND(C{r_cd}*D{r_ut},2)", t.utility_pct / 100.0, f"=IF($C${r_tot}=0,0,C{r_ut}/$C${r_tot})", "Margen del contratista sobre Costo Directo"),
        (r_sub, "1.4", "Subtotal sin IGV", f"=SUM(C{r_cd}:C{r_ut})", None, f"=IF($C${r_tot}=0,0,C{r_sub}/$C${r_tot})", "Costo Directo + GG + Utilidad"),
        (r_igv, "1.5", "IGV (Impuesto General a las Ventas)", f"=ROUND(C{r_sub}*D{r_igv},2)", t.igv_pct / 100.0, f"=IF($C${r_tot}=0,0,C{r_igv}/$C${r_tot})", "Tasa vigente Perú (18 %)"),
        (r_tot, "1.6", "PRESUPUESTO TOTAL DE OBRA (S/)", f"=C{r_sub}+C{r_igv}", None, f"=IF($C${r_tot}=0,0,C{r_tot}/$C${r_tot})", "Base contractual inc. IGV"),
        (
            r_cont,
            "1.7",
            "Contingencia recomendada Monte Carlo (P80 — informativa)",
            float(risk.recommended_contingency_pen) if risk else 0.0,
            (risk.recommended_contingency_pct / 100.0) if risk else 0.0,
            f"=IF($C${r_tot}=0,0,C{r_cont}/$C${r_tot})",
            f"Simulación P80 ({risk.iterations} iter.)" if risk else "Ejecutar simulación de riesgo para calcular",
        ),
        (
            r_p80,
            "1.8",
            "PRESUPUESTO TOTAL CON RESERVA P80 (S/)",
            f"=C{r_tot}+C{r_cont}",
            None,
            None,
            "Presupuesto objetivo con cobertura al 80 % de confianza",
        ),
    ]

    for r_idx, code_s, concept, val, rate, pct_f, note in pie_rows:
        ws_res.cell(r_idx, 1, code_s).alignment = Alignment(horizontal="center")
        ws_res.cell(r_idx, 2, concept)
        c_val = ws_res.cell(r_idx, 3, val)
        c_val.number_format = _FMT_PEN
        if rate is not None:
            c_rate = ws_res.cell(r_idx, 4, rate)
            c_rate.number_format = _FMT_PCT
            c_rate.font = Font(name="Calibri", size=10, color="0000FF")
        if pct_f is not None:
            c_pct = ws_res.cell(r_idx, 5, pct_f)
            c_pct.number_format = _FMT_PCT
        ws_res.cell(r_idx, 6, note)

        is_total = r_idx in (r_tot, r_p80)
        is_sub = r_idx == r_sub
        for col in range(1, 7):
            cell = ws_res.cell(r_idx, col)
            cell.border = _BORDER_TOTAL if is_total else _BORDER_CELL
            if is_total:
                cell.fill = PatternFill("solid", fgColor=_NAVY if r_idx == r_tot else _TEAL)
                cell.font = Font(name="Calibri", size=10, bold=True, color="FFFFFF")
            elif is_sub:
                cell.fill = PatternFill("solid", fgColor=_TINT_GRAY)
                cell.font = font_sub
            elif col != 4 or rate is None:
                cell.font = font_norm

    # Sección 2: Costos Hundidos (separando Inversión Total vs Costo Relevante para Decidir)
    sec2_row = 20
    ws_res.merge_cells(start_row=sec2_row, start_column=1, end_row=sec2_row, end_column=6)
    s2 = ws_res.cell(
        sec2_row,
        1,
        "2. COSTOS HUNDIDOS (REFERENCIAL EDITABLE — INVERSIÓN TOTAL VS. COSTO RELEVANTE)",
    )
    s2.font = Font(name="Calibri", size=11, bold=True, color=_NAVY)
    s2.fill = PatternFill("solid", fgColor=_TINT_AMBER)

    _style_table_header(
        ws_res,
        21,
        ["N°", "Concepto", "Monto (S/)", "Entidad / Proveedor", "Estado", "¿Entra en la decisión?"],
    )

    sunk_start = 22
    for i, (concept, vendor, amount, status) in enumerate(_DEFAULT_SUNK_COSTS):
        rr = sunk_start + i
        ws_res.cell(rr, 1, i + 1).alignment = Alignment(horizontal="center")
        ws_res.cell(rr, 2, concept)
        c_amt = ws_res.cell(rr, 3, amount)
        c_amt.number_format = _FMT_PEN
        ws_res.cell(rr, 4, vendor)
        ws_res.cell(rr, 5, status).alignment = Alignment(horizontal="center")
        ws_res.cell(
            rr,
            6,
            f'=IF(E{rr}="Pagado","No – hundido (irrecuperable)","Sí – aún evitable")',
        )
        for col in range(1, 7):
            cell = ws_res.cell(rr, col)
            cell.font = Font(name="Calibri", size=10, color="0000FF" if col in (3, 5) else _SLATE_DARK)
            cell.border = _BORDER_CELL
    sunk_end = sunk_start + len(_DEFAULT_SUNK_COSTS) - 1

    r_sunk_paid = sunk_end + 1
    r_sunk_pend = sunk_end + 2
    r_inv_total = sunk_end + 3
    r_rel_cost = sunk_end + 4

    decision_rows = [
        (r_sunk_paid, "Total costos hundidos (Pagados, irrecuperables)", f'=SUMIF(E{sunk_start}:E{sunk_end},"Pagado",C{sunk_start}:C{sunk_end})', "No influye en la decisión de continuar", _TINT_GRAY),
        (r_sunk_pend, "Total gastos previos por pagar (aún evitables)", f'=SUMIF(E{sunk_start}:E{sunk_end},"Por pagar",C{sunk_start}:C{sunk_end})', "Sí es evitable antes de ejecutar", _TINT_GRAY),
        (r_inv_total, "INVERSIÓN TOTAL DEL PROYECTO (Obra + Hundidos + Por pagar)", f"=C{r_tot}+C{r_sunk_paid}+C{r_sunk_pend}", "Desembolso histórico + obra", _TINT_AMBER),
        (r_rel_cost, "COSTO RELEVANTE PARA DECIDIR (Obra + Por pagar evitable)", f"=C{r_tot}+C{r_sunk_pend}", "Base económica para decidir continuar", _TINT_TEAL),
    ]
    for rr, label, formula, obs, bg in decision_rows:
        ws_res.cell(rr, 2, label)
        c_f = ws_res.cell(rr, 3, formula)
        c_f.number_format = _FMT_PEN
        ws_res.cell(rr, 6, obs)
        for col in range(1, 7):
            cell = ws_res.cell(rr, col)
            cell.font = font_sub if rr in (r_inv_total, r_rel_cost) else font_norm
            cell.fill = PatternFill("solid", fgColor=bg)
            cell.border = _BORDER_CELL

    _set_col_widths(ws_res, [10, 48, 20, 22, 16, 40])

    # -- Hoja 3: Planilla_Metrados -- #
    _style_banner(
        ws_met,
        9,
        f"PLANILLA DE METRADOS TRAZABLE POR ELEMENTO BIM — {project_name}",
        f"Trazabilidad: Costo → Partida → Fórmula → ElementId · {len(budget.lines)} líneas",
    )
    _style_table_header(
        ws_met,
        4,
        [
            "ElementId",
            "Código",
            "Partida",
            "Fórmula",
            "Metrado",
            "Unidad",
            "P.U. (S/)",
            "Parcial (S/)",
            "Origen",
        ],
    )
    ws_met.freeze_panes = "A5"

    m_row = 5
    for line in budget.lines:
        ws_met.cell(m_row, 1, line.element_id)
        ws_met.cell(m_row, 2, line.code).alignment = Alignment(horizontal="center")
        ws_met.cell(m_row, 3, line.name)
        ws_met.cell(m_row, 4, line.formula)
        c_q = ws_met.cell(m_row, 5, float(line.quantity))
        c_q.number_format = _FMT_QTY
        ws_met.cell(m_row, 6, line.unit).alignment = Alignment(horizontal="center")
        c_p = ws_met.cell(m_row, 7, float(line.unit_price_pen))
        c_p.number_format = _FMT_PEN
        c_s = ws_met.cell(m_row, 8, f"=ROUND(E{m_row}*G{m_row},2)")
        c_s.number_format = _FMT_PEN
        ws_met.cell(m_row, 9, "Modelado" if line.origin == "modeled" else "Fantasma (APU)")
        for col in range(1, 10):
            cell = ws_met.cell(m_row, col)
            cell.font = font_norm
            cell.border = _BORDER_CELL
        m_row += 1

    ws_met.cell(m_row, 3, "TOTAL PLANILLA DE METRADOS (COSTO DIRECTO)")
    c_mt = ws_met.cell(m_row, 8, f"=SUM(H5:H{m_row - 1})" if m_row > 5 else 0.0)
    c_mt.number_format = _FMT_PEN
    for col in range(1, 10):
        cell = ws_met.cell(m_row, col)
        cell.font = Font(name="Calibri", size=10, bold=True, color="FFFFFF")
        cell.fill = PatternFill("solid", fgColor=_NAVY)
        cell.border = _BORDER_TOTAL
    _set_col_widths(ws_met, [16, 13, 38, 22, 13, 9, 14, 16, 16])

    # -- Hoja 4: Fases_FlujoCaja -- #
    _style_banner(
        ws_fas,
        10,
        f"PROGRAMACIÓN POR FASES Y FLUJO DE CAJA (CURVA S) — {project_name}",
        f"Duración total: {phases.total_weeks} semanas · 4 fases constructivas",
    )
    _style_table_header(
        ws_fas,
        4,
        [
            "Fase",
            "Descripción",
            "Sem. Inicio",
            "Duración (sem)",
            "Partidas",
            "Elementos",
            "Costo Directo (S/)",
            "GG + Util. (S/)",
            "IGV (S/)",
            "Total Fase (S/)",
        ],
    )
    f_row = 5
    for p in phases.phases:
        ws_fas.cell(f_row, 1, p.phase_id).alignment = Alignment(horizontal="center")
        ws_fas.cell(f_row, 2, p.name)
        ws_fas.cell(f_row, 3, p.start_week).alignment = Alignment(horizontal="center")
        ws_fas.cell(f_row, 4, p.duration_weeks).alignment = Alignment(horizontal="center")
        ws_fas.cell(f_row, 5, p.part_count).alignment = Alignment(horizontal="center")
        ws_fas.cell(f_row, 6, len(p.element_ids)).alignment = Alignment(horizontal="center")
        c_d = ws_fas.cell(f_row, 7, float(p.totals.direct_cost_pen))
        c_d.number_format = _FMT_PEN
        c_gu = ws_fas.cell(f_row, 8, float(p.totals.gg_pen + p.totals.utility_pen))
        c_gu.number_format = _FMT_PEN
        c_ig = ws_fas.cell(f_row, 9, float(p.totals.igv_pen))
        c_ig.number_format = _FMT_PEN
        c_tp = ws_fas.cell(f_row, 10, f"=G{f_row}+H{f_row}+I{f_row}")
        c_tp.number_format = _FMT_PEN
        for col in range(1, 11):
            cell = ws_fas.cell(f_row, col)
            cell.font = font_norm
            cell.border = _BORDER_CELL
        f_row += 1

    ws_fas.cell(f_row, 2, "TOTAL FASES")
    for col_i, col_l in ((7, "G"), (8, "H"), (9, "I"), (10, "J")):
        c = ws_fas.cell(f_row, col_i, f"=SUM({col_l}5:{col_l}{f_row - 1})")
        c.number_format = _FMT_PEN
    for col in range(1, 11):
        cell = ws_fas.cell(f_row, col)
        cell.font = Font(name="Calibri", size=10, bold=True, color="FFFFFF")
        cell.fill = PatternFill("solid", fgColor=_NAVY)
        cell.border = _BORDER_TOTAL

    cf_header = f_row + 2
    ws_fas.merge_cells(start_row=cf_header, start_column=1, end_row=cf_header, end_column=10)
    c_cf_title = ws_fas.cell(cf_header, 1, "FLUJO DE CAJA SEMANAL Y GANTT DE FASES (CURVA S)")
    c_cf_title.font = font_spec
    c_cf_title.fill = fill_spec

    _style_table_header(
        ws_fas,
        cf_header + 1,
        [
            "Semana",
            "Fases Activas",
            "F1",
            "F2",
            "F3",
            "F4",
            "Directo Semanal (S/)",
            "Total Semanal (S/)",
            "Acumulado (S/)",
            "% Acumulado",
        ],
    )
    cf_start = cf_header + 2
    for idx, cw in enumerate(phases.cashflow):
        rr = cf_start + idx
        ws_fas.cell(rr, 1, f"S{cw.week:02d}").alignment = Alignment(horizontal="center")
        ws_fas.cell(rr, 2, ", ".join(cw.active_phases))
        for j, pid in enumerate(("F1", "F2", "F3", "F4"), start=3):
            c_g = ws_fas.cell(rr, j, "■" if pid in cw.active_phases else "")
            c_g.alignment = Alignment(horizontal="center")
            if pid in cw.active_phases:
                c_g.fill = PatternFill("solid", fgColor=_TINT_TEAL)
                c_g.font = Font(name="Calibri", size=11, bold=True, color=_TEAL)
        c_wd = ws_fas.cell(rr, 7, float(cw.weekly_direct_pen))
        c_wd.number_format = _FMT_PEN
        c_wt = ws_fas.cell(rr, 8, float(cw.weekly_total_pen))
        c_wt.number_format = _FMT_PEN
        c_ac = ws_fas.cell(rr, 9, f"=H{rr}" if idx == 0 else f"=I{rr - 1}+H{rr}")
        c_ac.number_format = _FMT_PEN
        c_pc = ws_fas.cell(rr, 10, cw.cumulative_pct / 100.0)
        c_pc.number_format = _FMT_PCT
        for col in range(1, 11):
            cell = ws_fas.cell(rr, col)
            if col not in (3, 4, 5, 6):
                cell.font = font_norm
            cell.border = _BORDER_CELL

    _set_col_widths(ws_fas, [10, 32, 11, 13, 10, 11, 18, 18, 18, 15])

    # -- Hoja 5: Auditoria_Riesgos -- #
    _style_banner(
        ws_aud,
        8,
        f"AUDITORÍA BIM 5D Y ANÁLISIS DE RIESGOS MONTE CARLO — {project_name}",
        audit.executive_summary[:180],
    )
    _style_table_header(
        ws_aud,
        4,
        [
            "ID",
            "Tipo",
            "Severidad",
            "Partida",
            "ElementId",
            "Impacto Est. (S/)",
            "Ref. Normativa",
            "Detalle de Hallazgo",
        ],
    )
    a_row = 5
    for alert in audit.alerts:
        ws_aud.cell(a_row, 1, alert.id).alignment = Alignment(horizontal="center")
        ws_aud.cell(a_row, 2, alert.type)
        c_sev = ws_aud.cell(a_row, 3, alert.severity.upper())
        c_sev.alignment = Alignment(horizontal="center")
        if alert.severity == "high":
            c_sev.fill = PatternFill("solid", fgColor=_TINT_RED)
            c_sev.font = Font(name="Calibri", size=10, bold=True, color="B91C1C")
        elif alert.severity == "medium":
            c_sev.fill = PatternFill("solid", fgColor=_TINT_AMBER)
            c_sev.font = Font(name="Calibri", size=10, bold=True, color="B45309")
        else:
            c_sev.font = font_norm
        ws_aud.cell(a_row, 4, alert.part_code or "—").alignment = Alignment(horizontal="center")
        ws_aud.cell(a_row, 5, alert.element_id or "—").alignment = Alignment(horizontal="center")
        c_imp = ws_aud.cell(
            a_row,
            6,
            float(alert.estimated_impact_pen) if alert.estimated_impact_pen is not None else 0.0,
        )
        c_imp.number_format = _FMT_PEN
        ws_aud.cell(a_row, 7, alert.norm_reference or "—")
        ws_aud.cell(a_row, 8, alert.message)
        for col in range(1, 9):
            cell = ws_aud.cell(a_row, col)
            if col != 3:
                cell.font = font_norm
            cell.border = _BORDER_CELL
        a_row += 1

    if not audit.alerts:
        ws_aud.merge_cells(start_row=a_row, start_column=1, end_row=a_row, end_column=8)
        ws_aud.cell(a_row, 1, "Sin alertas registradas en esta versión del modelo.").font = font_norm
        a_row += 1

    r_start = a_row + 2
    ws_aud.merge_cells(start_row=r_start, start_column=1, end_row=r_start, end_column=8)
    c_rt = ws_aud.cell(r_start, 1, "ANÁLISIS DE RIESGOS MONTE CARLO (P50 / P80 / P95 Y DRIVERS)")
    c_rt.font = font_spec
    c_rt.fill = fill_spec

    if risk is not None:
        summary_pairs = [
            ("Región / Factor INEI", f"{risk.region_label} ({risk.region_factor:.2f})"),
            ("Tipo de cambio USD/PEN", f"S/ {risk.usd_pen_rate:.3f} ({risk.usd_source})"),
            ("Iteraciones / Semilla", f"{risk.iterations:,} / seed={risk.seed}"),
            ("Presupuesto Base Total", float(risk.base_total_pen)),
            ("Percentil P50 (Mediana)", float(risk.p50_total_pen)),
            ("Percentil P80 (Objetivo)", float(risk.p80_total_pen)),
            ("Percentil P95 (Estrés)", float(risk.p95_total_pen)),
            (
                f"Contingencia Recomendada P80 ({risk.recommended_contingency_pct:.2f} %)",
                float(risk.recommended_contingency_pen),
            ),
        ]
        rr = r_start + 1
        for label, val in summary_pairs:
            ws_aud.cell(rr, 1, label).font = font_sub
            ws_aud.merge_cells(start_row=rr, start_column=1, end_row=rr, end_column=3)
            c_v = ws_aud.cell(rr, 4, val)
            ws_aud.merge_cells(start_row=rr, start_column=4, end_row=rr, end_column=6)
            if isinstance(val, float):
                c_v.number_format = _FMT_PEN
            c_v.font = font_norm
            for col in range(1, 7):
                ws_aud.cell(rr, col).border = _BORDER_CELL
            rr += 1

        rr += 1
        _style_table_header(
            ws_aud,
            rr,
            [
                "Driver de Costo",
                "Base Directa (S/)",
                "Volatilidad (%)",
                "Sensible USD",
                "Impacto Bajo P10 (S/)",
                "Impacto Alto P90 (S/)",
                "% Varianza",
                "Interpretación",
            ],
        )
        rr += 1
        for drv in risk.drivers:
            ws_aud.cell(rr, 1, drv.driver)
            c_b = ws_aud.cell(rr, 2, float(drv.base_pen))
            c_b.number_format = _FMT_PEN
            c_v = ws_aud.cell(rr, 3, drv.volatility_pct / 100.0)
            c_v.number_format = _FMT_PCT
            ws_aud.cell(rr, 4, "Sí" if drv.usd_sensitive else "No").alignment = Alignment(horizontal="center")
            c_l = ws_aud.cell(rr, 5, float(drv.low_impact_pen))
            c_l.number_format = _FMT_PEN
            c_h = ws_aud.cell(rr, 6, float(drv.high_impact_pen))
            c_h.number_format = _FMT_PEN
            c_s = ws_aud.cell(rr, 7, drv.variance_share_pct / 100.0)
            c_s.number_format = _FMT_PCT
            ws_aud.cell(
                rr,
                8,
                "Alta sensibilidad cambiaria" if drv.usd_sensitive else "Insumo predominantemente local",
            )
            for col in range(1, 9):
                cell = ws_aud.cell(rr, col)
                cell.font = font_norm
                cell.border = _BORDER_CELL
            rr += 1

        rr += 1
        ws_aud.cell(rr, 1, "Supuestos del modelo de riesgo:").font = font_sub
        rr += 1
        for assumption in risk.assumptions:
            ws_aud.merge_cells(start_row=rr, start_column=1, end_row=rr, end_column=8)
            ws_aud.cell(rr, 1, f"• {assumption}").font = Font(name="Calibri", size=9, italic=True, color=_SLATE_MUTED)
            rr += 1
    else:
        ws_aud.cell(
            r_start + 1,
            1,
            "Simulación Monte Carlo no incluida en esta exportación.",
        ).font = font_norm

    _set_col_widths(ws_aud, [24, 18, 13, 14, 18, 18, 22, 52])

    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


# --------------------------------------------------------------------------- #
# 2. Generador de reporte ejecutivo en Typst + compilación a PDF
# --------------------------------------------------------------------------- #


def _typ_escape(text: object) -> str:
    """Escapa caracteres especiales de marcado Typst para contenido seguro."""
    s = str(text if text is not None else "")
    s = s.replace("\r\n", " ").replace("\n", " ").replace("\r", " ")
    # Escapar primero la barra invertida y luego los delimitadores de Typst
    for ch in ("\\", "#", "$", "*", "_", "@", "<", ">", "[", "]", '"', "`", "~"):
        s = s.replace(ch, f"\\{ch}")
    return s


def _fmt_pen(val: Decimal | float) -> str:
    return f"S/ {float(val):,.2f}"


def build_expediente_typst(
    project_name: str,
    project_id: str,
    budget: ModelBudget,
    phases: PhasesReport,
    audit: AuditResponse,
    risk: RiskReport | None = None,
    norm_chunks: list[NormChunk] | None = None,
) -> str:
    """Construye el código fuente Typst de un reporte técnico ejecutivo A4."""
    today_str = date.today().isoformat()
    t = phases.totals
    high_alerts = sum(1 for a in audit.alerts if a.severity == "high")
    med_alerts = sum(1 for a in audit.alerts if a.severity == "medium")
    low_alerts = sum(1 for a in audit.alerts if a.severity == "low")

    lines: list[str] = [
        '#set page(paper: "a4", margin: (top: 2cm, bottom: 2cm, x: 1.8cm),',
        '  header: align(right, text(size: 8pt, fill: rgb("#64748b"))['
        f'KipuBIM 5D · {_typ_escape(project_name)} · v{_typ_escape(budget.version)}'
        ']),',
        '  footer: context align(center, text(size: 8pt, fill: rgb("#64748b"))['
        'Expediente Técnico BIM 5D · R.D. N.° 073-2010/VIVIENDA · Página '
        '#counter(page).display("1 / 1", both: true)'
        '])',
        ')',
        '#set text(size: 9.5pt, fill: rgb("#1e293b"), lang: "es")',
        '#set par(justify: true, leading: 0.6em)',
        '#show heading.where(level: 2): it => [',
        '  #v(10pt)',
        '  #text(size: 11.5pt, weight: "bold", fill: rgb("#0f3d4c"))[#it.body]',
        '  #v(2pt)',
        '  #line(length: 100%, stroke: 1pt + rgb("#0d9488"))',
        '  #v(4pt)',
        ']',
        '',
        '// Portada ejecutiva',
        '#box(width: 100%, fill: rgb("#0f3d4c"), inset: 16pt, radius: 6pt)[',
        '  #text(size: 9pt, weight: "bold", fill: rgb("#5eead4"))[KIPUBIM 5D · EXPEDIENTE TÉCNICO DE COSTOS Y AUDITORÍA BIM]',
        '  #v(4pt)',
        f'  #text(size: 17pt, weight: "bold", fill: white)[{_typ_escape(project_name)}]',
        '  #v(4pt)',
        '  #text(size: 9pt, fill: rgb("#e2e8f0"))['
        f'Proyecto: {_typ_escape(project_id)}  |  Versión: {_typ_escape(budget.version)}  |  '
        f'Fecha: {_typ_escape(today_str)}  |  Norma: R.D. N.° 073-2010/VIVIENDA'
        ']',
        ']',
        '#v(10pt)',
        '',
        '// Tarjetas KPI',
        '#grid(columns: (1fr, 1fr, 1fr, 1fr), gutter: 8pt,',
        '  box(fill: rgb("#f8fafc"), stroke: 0.6pt + rgb("#cbd5e1"), inset: 9pt, radius: 4pt)['
        '#text(size: 7.5pt, fill: rgb("#64748b"))[COSTO DIRECTO]\\ '
        f'#text(size: 11.5pt, weight: "bold", fill: rgb("#0f3d4c"))[{_typ_escape(_fmt_pen(t.direct_cost_pen))}]],',
        '  box(fill: rgb("#f0fdfa"), stroke: 0.8pt + rgb("#0d9488"), inset: 9pt, radius: 4pt)['
        '#text(size: 7.5pt, fill: rgb("#0f766e"))[TOTAL OBRA (INC. IGV)]\\ '
        f'#text(size: 11.5pt, weight: "bold", fill: rgb("#0f3d4c"))[{_typ_escape(_fmt_pen(t.total_pen))}]],',
        '  box(fill: rgb("#f8fafc"), stroke: 0.6pt + rgb("#cbd5e1"), inset: 9pt, radius: 4pt)['
        '#text(size: 7.5pt, fill: rgb("#64748b"))[PLAZO PROGRAMADO]\\ '
        f'#text(size: 11.5pt, weight: "bold", fill: rgb("#0f3d4c"))[{phases.total_weeks} semanas]],',
        '  box(fill: rgb("#f8fafc"), stroke: 0.6pt + rgb("#cbd5e1"), inset: 9pt, radius: 4pt)['
        '#text(size: 7.5pt, fill: rgb("#64748b"))[ALERTAS AUDITORÍA]\\ '
        f'#text(size: 11.5pt, weight: "bold", fill: rgb("#0f3d4c"))[{len(audit.alerts)} ({high_alerts} alta)]],',
        ')',
        '',
        '== 1. Pie de Presupuesto de Obra',
        '#table(',
        '  columns: (1fr, auto, auto),',
        '  inset: 6pt,',
        '  stroke: 0.4pt + rgb("#cbd5e1"),',
        '  fill: (_, row) => if row == 0 { rgb("#0f3d4c") } else if row == 6 { rgb("#f0fdfa") } else { none },',
        '  align: (left, right, right),',
        '  text(fill: white, weight: "bold")[Concepto], text(fill: white, weight: "bold")[Tasa], text(fill: white, weight: "bold")[Monto (S/)],',
        f'  [Costo Directo Variable (partidas BIM)], [—], [{_typ_escape(_fmt_pen(t.direct_cost_pen))}],',
        f'  [Gastos Generales], [{t.gg_pct:.1f} %], [{_typ_escape(_fmt_pen(t.gg_pen))}],',
        f'  [Utilidad], [{t.utility_pct:.1f} %], [{_typ_escape(_fmt_pen(t.utility_pen))}],',
        f'  [*Subtotal sin IGV*], [—], [*{_typ_escape(_fmt_pen(t.subtotal_pen))}*],',
        f'  [IGV (Impuesto General a las Ventas)], [{t.igv_pct:.1f} %], [{_typ_escape(_fmt_pen(t.igv_pen))}],',
        f'  [*PRESUPUESTO TOTAL DE OBRA*], [*100.0 %*], [*{_typ_escape(_fmt_pen(t.total_pen))}*],',
        ')',
    ]

    # Sección 2: Partidas por especialidad
    lines.append('')
    lines.append('== 2. Resumen de Partidas por Especialidad')
    by_spec = _aggregate_partidas(budget.lines)
    if by_spec:
        lines.extend([
            '#table(',
            '  columns: (auto, 1fr, auto, auto, auto, auto),',
            '  inset: 5pt,',
            '  stroke: 0.35pt + rgb("#cbd5e1"),',
            '  fill: (_, row) => if row == 0 { rgb("#0f3d4c") } else { none },',
            '  align: (left, left, center, right, right, right),',
            '  text(size: 8.5pt, fill: white, weight: "bold")[Código],'
            '  text(size: 8.5pt, fill: white, weight: "bold")[Partida],'
            '  text(size: 8.5pt, fill: white, weight: "bold")[Und],'
            '  text(size: 8.5pt, fill: white, weight: "bold")[Metrado],'
            '  text(size: 8.5pt, fill: white, weight: "bold")[P.U.],'
            '  text(size: 8.5pt, fill: white, weight: "bold")[Parcial],',
        ])
        for spec, items in by_spec.items():
            spec_sub = _money(sum((it["subtotal_pen"] for it in items), Decimal("0.00")))
            lines.append(
                f'  table.cell(colspan: 5, fill: rgb("#f0fdfa"))[*{_typ_escape(_SPECIALTY_LABELS.get(spec, spec))}*],'
                f'  table.cell(fill: rgb("#f0fdfa"))[*{_typ_escape(_fmt_pen(spec_sub))}*],'
            )
            for it in items:
                lines.append(
                    f'  text(size: 8.5pt)[{_typ_escape(it["code"])}],'
                    f'  text(size: 8.5pt)[{_typ_escape(it["name"])}],'
                    f'  text(size: 8.5pt)[{_typ_escape(it["unit"])}],'
                    f'  text(size: 8.5pt)[{float(it["quantity"]):,.2f}],'
                    f'  text(size: 8.5pt)[{float(it["unit_price_pen"]):,.2f}],'
                    f'  text(size: 8.5pt)[{_typ_escape(_fmt_pen(it["subtotal_pen"]))}],'
                )
        lines.append(')')
    else:
        lines.append('No existen partidas costeadas en esta versión del modelo.')

    # Sección 3: Fases constructivas y flujo de caja
    lines.extend([
        '',
        '== 3. Fases Constructivas y Flujo de Caja (Curva S)',
        '#table(',
        '  columns: (auto, 1fr, auto, auto, auto, auto),',
        '  inset: 5pt,',
        '  stroke: 0.35pt + rgb("#cbd5e1"),',
        '  fill: (_, row) => if row == 0 { rgb("#0f3d4c") } else { none },',
        '  align: (center, left, center, center, right, right),',
        '  text(size: 8.5pt, fill: white, weight: "bold")[Fase],'
        '  text(size: 8.5pt, fill: white, weight: "bold")[Descripción],'
        '  text(size: 8.5pt, fill: white, weight: "bold")[Semanas],'
        '  text(size: 8.5pt, fill: white, weight: "bold")[Partidas],'
        '  text(size: 8.5pt, fill: white, weight: "bold")[Directo (S/)],'
        '  text(size: 8.5pt, fill: white, weight: "bold")[Total inc. IGV],',
    ])
    for p in phases.phases:
        end_w = p.start_week + p.duration_weeks - 1
        lines.append(
            f'  [{_typ_escape(p.phase_id)}],'
            f'  [{_typ_escape(p.name)}],'
            f'  [S{p.start_week}–S{end_w} ({p.duration_weeks} sem)],'
            f'  [{p.part_count}],'
            f'  [{_typ_escape(_fmt_pen(p.totals.direct_cost_pen))}],'
            f'  [{_typ_escape(_fmt_pen(p.totals.total_pen))}],'
        )
    lines.append(')')

    if phases.cashflow:
        lines.extend([
            '#v(6pt)',
            '#table(',
            '  columns: (auto, 1fr, auto, auto, auto),',
            '  inset: 4.5pt,',
            '  stroke: 0.35pt + rgb("#cbd5e1"),',
            '  fill: (_, row) => if row == 0 { rgb("#0d9488") } else { none },',
            '  align: (center, left, right, right, right),',
            '  text(size: 8pt, fill: white, weight: "bold")[Sem.],'
            '  text(size: 8pt, fill: white, weight: "bold")[Fases Activas],'
            '  text(size: 8pt, fill: white, weight: "bold")[Flujo Semanal],'
            '  text(size: 8pt, fill: white, weight: "bold")[Acumulado],'
            '  text(size: 8pt, fill: white, weight: "bold")[% Curva S],',
        ])
        for cw in phases.cashflow:
            lines.append(
                f'  text(size: 8pt)[S{cw.week:02d}],'
                f'  text(size: 8pt)[{_typ_escape(", ".join(cw.active_phases) or "—")}],'
                f'  text(size: 8pt)[{_typ_escape(_fmt_pen(cw.weekly_total_pen))}],'
                f'  text(size: 8pt)[{_typ_escape(_fmt_pen(cw.cumulative_total_pen))}],'
                f'  text(size: 8pt)[{cw.cumulative_pct:.1f} %],'
            )
        lines.append(')')

    # Sección 4: Auditoría BIM 5D
    lines.extend([
        '',
        '== 4. Resumen de Auditoría BIM 5D',
        f'{_typ_escape(audit.executive_summary)}',
        '#v(4pt)',
        f'Distribución de alertas: *{high_alerts} alta*, *{med_alerts} media*, *{low_alerts} baja*.',
    ])
    if audit.alerts:
        lines.extend([
            '#v(4pt)',
            '#table(',
            '  columns: (auto, auto, auto, 1fr),',
            '  inset: 5pt,',
            '  stroke: 0.35pt + rgb("#cbd5e1"),',
            '  fill: (_, row) => if row == 0 { rgb("#0f3d4c") } else { none },',
            '  align: (center, center, right, left),',
            '  text(size: 8pt, fill: white, weight: "bold")[ID],'
            '  text(size: 8pt, fill: white, weight: "bold")[Severidad],'
            '  text(size: 8pt, fill: white, weight: "bold")[Impacto],'
            '  text(size: 8pt, fill: white, weight: "bold")[Hallazgo],',
        ])
        for alert in audit.alerts[:15]:
            imp_s = _fmt_pen(alert.estimated_impact_pen) if alert.estimated_impact_pen is not None else "—"
            lines.append(
                f'  text(size: 8pt)[{_typ_escape(alert.id)}],'
                f'  text(size: 8pt, weight: "bold")[{_typ_escape(alert.severity.upper())}],'
                f'  text(size: 8pt)[{_typ_escape(imp_s)}],'
                f'  text(size: 8pt)[{_typ_escape(alert.message)}],'
            )
        lines.append(')')
        if len(audit.alerts) > 15:
            lines.append(
                f'#text(size: 8pt, fill: rgb("#64748b"))[Mostrando 15 de {len(audit.alerts)} alertas. '
                'Consulte el anexo Excel para el detalle completo.]'
            )

    # Sección 5: Riesgo Monte Carlo
    if risk is not None:
        lines.extend([
            '',
            '== 5. Análisis de Riesgos y Contingencia (Monte Carlo)',
            f'Simulación determinista de *{risk.iterations:,} iteraciones* (semilla {risk.seed}) para '
            f'*{_typ_escape(risk.region_label)}* (factor INEI {risk.region_factor:.2f}) con tipo de cambio '
            f'USD/PEN = *{risk.usd_pen_rate:.3f}* ({_typ_escape(risk.usd_source)}).',
            '#v(5pt)',
            '#table(',
            '  columns: (1fr, 1fr, 1fr, 1fr),',
            '  inset: 6pt,',
            '  stroke: 0.4pt + rgb("#cbd5e1"),',
            '  fill: (_, row) => if row == 0 { rgb("#0f3d4c") } else { rgb("#f8fafc") },',
            '  align: center,',
            '  text(size: 8.5pt, fill: white, weight: "bold")[Base Total],'
            '  text(size: 8.5pt, fill: white, weight: "bold")[P50 (Mediana)],'
            '  text(size: 8.5pt, fill: white, weight: "bold")[P80 (Objetivo)],'
            '  text(size: 8.5pt, fill: white, weight: "bold")[P95 (Estrés)],',
            f'  [{_typ_escape(_fmt_pen(risk.base_total_pen))}],'
            f'  [{_typ_escape(_fmt_pen(risk.p50_total_pen))}],'
            f'  [*{_typ_escape(_fmt_pen(risk.p80_total_pen))}*],'
            f'  [{_typ_escape(_fmt_pen(risk.p95_total_pen))}],',
            ')',
            '#v(4pt)',
            f'*Contingencia recomendada (P80 − Base):* {_typ_escape(_fmt_pen(risk.recommended_contingency_pen))} '
            f'({risk.recommended_contingency_pct:.2f} % del presupuesto total).',
        ])
        if risk.drivers:
            lines.extend([
                '#v(5pt)',
                '#table(',
                '  columns: (1fr, auto, auto, auto, auto),',
                '  inset: 4.5pt,',
                '  stroke: 0.35pt + rgb("#cbd5e1"),',
                '  fill: (_, row) => if row == 0 { rgb("#0d9488") } else { none },',
                '  align: (left, right, center, right, right),',
                '  text(size: 8pt, fill: white, weight: "bold")[Driver de Riesgo],'
                '  text(size: 8pt, fill: white, weight: "bold")[Base Directa],'
                '  text(size: 8pt, fill: white, weight: "bold")[Volatilidad],'
                '  text(size: 8pt, fill: white, weight: "bold")[P90 (+)],'
                '  text(size: 8pt, fill: white, weight: "bold")[% Varianza],',
            ])
            for drv in risk.drivers[:6]:
                lines.append(
                    f'  text(size: 8pt)[{_typ_escape(drv.driver)}],'
                    f'  text(size: 8pt)[{_typ_escape(_fmt_pen(drv.base_pen))}],'
                    f'  text(size: 8pt)[±{drv.volatility_pct:.0f} %],'
                    f'  text(size: 8pt)[{_typ_escape(_fmt_pen(drv.high_impact_pen))}],'
                    f'  text(size: 8pt)[{drv.variance_share_pct:.1f} %],'
                )
            lines.append(')')

    # Sección 6: Referencias Normativas
    if norm_chunks:
        sec_num = 6 if risk is not None else 5
        lines.extend([
            '',
            f'== {sec_num}. Referencias de la Norma Técnica de Metrados (R.D. 073-2010/VIVIENDA)',
        ])
        for chunk in norm_chunks[:5]:
            snippet = chunk.excerpt[:320].rstrip()
            if len(chunk.excerpt) > 320:
                snippet += "..."
            lines.append(
                f'- *{_typ_escape(chunk.section)} — {_typ_escape(chunk.title)}* '
                f'(pág. {chunk.page}): {_typ_escape(snippet)}'
            )

    # Aviso académico
    lines.extend([
        '',
        '#v(12pt)',
        '#box(width: 100%, fill: rgb("#f8fafc"), stroke: 0.5pt + rgb("#cbd5e1"), inset: 8pt, radius: 4pt)[',
        '  #text(size: 7.5pt, fill: rgb("#475569"))['
        '*Aviso técnico-académico:* Este documento ha sido generado automáticamente por KipuBIM 5D '
        'mediante cálculo determinista de metrados y precios unitarios del catálogo activo. Los '
        'precios referenciales, cuantías por defecto y parámetros probabilísticos deben ser '
        'validados por un ingeniero civil colegiado antes de su uso contractual o licitatorio.'
        ']',
        ']',
    ])

    return "\n".join(lines) + "\n"


def build_expediente_pdf(
    project_name: str,
    project_id: str,
    budget: ModelBudget,
    phases: PhasesReport,
    audit: AuditResponse,
    risk: RiskReport | None = None,
    norm_chunks: list[NormChunk] | None = None,
) -> tuple[bytes, str]:
    """Genera el código Typst y lo compila a bytes PDF válidos con ``typst.compile``."""
    typst_src = build_expediente_typst(
        project_name=project_name,
        project_id=project_id,
        budget=budget,
        phases=phases,
        audit=audit,
        risk=risk,
        norm_chunks=norm_chunks,
    )
    pdf_bytes = typst.compile(typst_src.encode("utf-8"))
    if not isinstance(pdf_bytes, (bytes, bytearray)):
        pdf_bytes = bytes(pdf_bytes)
    return bytes(pdf_bytes), typst_src
