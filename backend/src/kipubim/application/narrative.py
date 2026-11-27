"""Informes redactados por IA con verificación de cifras, y segunda opinión de clasificación."""

from __future__ import annotations

import json
import re
from collections import Counter
from decimal import Decimal, InvalidOperation
from typing import Literal

from pydantic import BaseModel

from ..domain.catalog import Catalog
from ..domain.models import AuditResponse, BudgetDiff, PreliminaryLine
from .ports import AIError, TextGenerator

ALERT_LABELS = {
    "duplicate_element": "elemento duplicado en el modelo",
    "duplicate_charge": "partida cobrada dos veces en el Excel",
    "quantity_mismatch": "desfase de metrado Excel vs. modelo",
    "ghost_item": "partida fantasma omitida",
    "omission": "partida omitida en el Excel",
    "unsupported_item": "partida del Excel sin respaldo en el modelo",
    "mismatch_2d3d": "desfase entre plano 2D y modelo 3D",
    "missing_in_3d": "elemento del plano que no está en el modelo",
    "missing_in_2d": "elemento del modelo que no está en el plano",
    "classification_review": "clasificación que requiere revisión",
}

SYSTEM_REPORT = (
    "Eres el redactor de informes de KipuBIM 5D, una herramienta de auditoría de presupuestos "
    "de construcción en el Perú. Escribes en español neutro, para gerencia, con tono técnico y "
    "sobrio. Reglas estrictas: (1) usa SOLO los datos del bloque HECHOS; (2) copia cada cifra "
    "exactamente como aparece en HECHOS, con su formato; (3) no calcules, no sumes, no "
    "redondees, no estimes ni inventes cifras, porcentajes, plazos ni fechas; (4) cita los "
    "elementos por su ElementId con el formato #1234; (5) máximo 5 oraciones, sin viñetas, "
    "sin títulos, sin markdown; (6) cierra recordando que la aprobación es del ingeniero."
)

SYSTEM_OPINION = (
    "Eres un ingeniero de costos peruano que conoce el Reglamento Nacional de Metrados. Te dan "
    "una línea de un presupuesto escrita a mano y una lista cerrada de partidas candidatas. "
    "Elige la candidata que corresponde o NINGUNA si ninguna corresponde. No puedes proponer "
    "códigos fuera de la lista. Explica en una oración por qué, en español."
)

_NUMBER = re.compile(r"\d[\d.,]*")


class AIText(BaseModel):
    text: str
    source: Literal["ai", "template"]
    model: str | None = None
    verified: bool
    note: str | None = None


class SecondOpinion(BaseModel):
    row: int
    available: bool
    code: str | None = None
    name: str | None = None
    reason: str | None = None
    model: str | None = None
    note: str | None = None


def _value(token: str) -> Decimal | None:
    token = token.rstrip(".,")
    if not token:
        return None
    # "14,850.00" → 14850.00 ; "6,2" (coma decimal) → 6.2
    if "," in token and "." in token:
        token = token.replace(",", "")
    elif "," in token:
        token = token.replace(",", "") if re.fullmatch(r"\d{1,3}(,\d{3})+", token) \
            else token.replace(",", ".")
    try:
        return Decimal(token)
    except InvalidOperation:
        return None


def numbers_in(text: str) -> set[Decimal]:
    return {v for v in (_value(t) for t in _NUMBER.findall(text)) if v is not None}


def unverified_numbers(text: str, facts: str) -> list[str]:
    """Cifras del texto que no aparecen en los hechos (si hay alguna, el texto se descarta)."""
    allowed = numbers_in(facts)
    return [t for t in _NUMBER.findall(text) if (v := _value(t)) is not None and v not in allowed]


def _pen(v: Decimal | None) -> str | None:
    if v is None:
        return None
    sign = "+" if v > 0 else ("−" if v < 0 else "")
    return f"{sign}S/ {abs(v):,.2f}"


def diff_facts(diff: BudgetDiff, top: int = 6) -> dict:
    return {
        "proyecto": diff.project_id,
        "de_version": diff.from_version,
        "a_version": diff.to_version,
        "total_antes": f"S/ {diff.total_before_pen:,.2f}",
        "total_despues": f"S/ {diff.total_after_pen:,.2f}",
        "variacion": _pen(diff.delta_pen),
        "variacion_porcentual": f"{diff.delta_pct:+.1f} %" if diff.delta_pct is not None else None,
        "elementos_con_cambios": len(diff.element_changes),
        "cambios_por_elemento": [
            {"elemento": f"#{c.element_id}", "categoria": c.category, "nivel": c.level,
             "estado": c.status, "variacion": _pen(c.delta_pen),
             "geometria": {k: [a, b] for k, (a, b) in c.geometry_changes.items()}}
            for c in sorted(diff.element_changes, key=lambda c: -abs(c.delta_pen))[:top]
        ],
        "partidas_con_mas_cambio": [
            {"codigo": c.code, "partida": c.name, "variacion": _pen(c.delta_pen)}
            for c in sorted(diff.code_changes, key=lambda c: -abs(c.delta_pen))[:top]
        ],
    }


def audit_facts(audit: AuditResponse, top: int = 8) -> dict:
    counts = Counter(a.type for a in audit.alerts)
    return {
        "proyecto": audit.project_id,
        "version": audit.version,
        "total": f"S/ {audit.total_cost_pen:,.2f}",
        "variacion_vs_anterior": _pen(audit.delta_vs_previous_pen),
        "alertas_totales": len(audit.alerts),
        "alertas_por_tipo": {ALERT_LABELS.get(t, t): n for t, n in counts.most_common()},
        "requieren_revision_del_ingeniero": sum(a.requires_engineer_review for a in audit.alerts),
        "alertas_principales": [
            {"id": a.id, "tipo": ALERT_LABELS.get(a.type, a.type), "severidad": a.severity,
             "mensaje": a.message, "impacto": _pen(a.estimated_impact_pen)}
            for a in audit.alerts[:top]
        ],
    }


class Narrator:
    """Redacta con IA si está disponible; si no, o si falla la verificación, usa la plantilla."""

    def __init__(self, generator: TextGenerator | None):
        self.generator = generator

    @property
    def model(self) -> str | None:
        return self.generator.model if self.generator else None

    def _report(self, instruction: str, facts: dict, fallback: str) -> AIText:
        if self.generator is None:
            return AIText(text=fallback, source="template", verified=True,
                          note="IA no configurada (falta GEMINI_API_KEY): texto de plantilla.")
        facts_txt = json.dumps(facts, ensure_ascii=False, indent=1)
        prompt = f"{instruction}\n\nHECHOS:\n{facts_txt}"
        try:
            text = self.generator.generate(SYSTEM_REPORT, prompt).strip()
        except AIError as exc:
            return AIText(text=fallback, source="template", verified=True, model=self.model,
                          note=f"IA no disponible ({exc}); texto de plantilla.")
        extra = unverified_numbers(text, facts_txt)
        if extra:
            return AIText(text=fallback, source="template", verified=True, model=self.model,
                          note="La IA escribió cifras que no están en los datos calculados "
                               f"({', '.join(extra[:5])}); se descartó su texto.")
        return AIText(text=text, source="ai", model=self.model, verified=True,
                      note="Redactado por IA. Todas las cifras se verificaron contra el motor.")

    def diff_report(self, diff: BudgetDiff) -> AIText:
        return self._report(
            "Redacta el informe ejecutivo del cambio de presupuesto entre las dos versiones del "
            "modelo: qué cambió, en qué elementos y cuánto varió el costo.",
            diff_facts(diff), diff.executive_summary)

    def audit_report(self, audit: AuditResponse) -> AIText:
        return self._report(
            "Redacta el resumen ejecutivo de la auditoría del presupuesto: hallazgos más "
            "importantes, su impacto y qué debe revisar el ingeniero.",
            audit_facts(audit), audit.executive_summary)

    def second_opinion(self, line: PreliminaryLine, catalog: Catalog) -> SecondOpinion:
        cands = line.classification.evidence.candidates
        if self.generator is None:
            return SecondOpinion(row=line.row, available=False,
                                 note="IA no configurada (falta GEMINI_API_KEY).")
        if not cands:
            return SecondOpinion(row=line.row, available=False, note="sin candidatas")
        options = [
            {"codigo": c.code, "partida": c.name, "unidad": catalog.apus[c.code].unit,
             "norma": catalog.apus[c.code].norm_reference}
            for c in cands if c.code in catalog.apus
        ]
        allowed = [o["codigo"] for o in options] + ["NINGUNA"]
        schema = {"type": "OBJECT", "properties": {
            "codigo": {"type": "STRING", "enum": allowed},
            "razon": {"type": "STRING"}}, "required": ["codigo", "razon"]}
        prompt = json.dumps({"linea": line.description_raw, "unidad": line.unit_raw,
                             "candidatas": options}, ensure_ascii=False)
        try:
            raw = json.loads(self.generator.generate(SYSTEM_OPINION, prompt, schema))
            code = raw["codigo"]
        except (AIError, ValueError, KeyError, TypeError) as exc:
            return SecondOpinion(row=line.row, available=False, model=self.model,
                                 note=f"IA no disponible ({exc}).")
        if code not in allowed:  # defensa extra: nunca se acepta un código inventado
            return SecondOpinion(row=line.row, available=False, model=self.model,
                                 note="La IA propuso un código fuera de las candidatas.")
        if code == "NINGUNA":
            return SecondOpinion(row=line.row, available=True, reason=raw.get("razon"),
                                 model=self.model)
        return SecondOpinion(row=line.row, available=True, code=code,
                             name=catalog.apus[code].name, reason=raw.get("razon"),
                             model=self.model,
                             note="Sugerencia de IA: requiere la aprobación del ingeniero.")
