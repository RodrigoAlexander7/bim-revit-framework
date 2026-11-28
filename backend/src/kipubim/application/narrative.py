"""Informes redactados por IA con verificación de cifras, y segunda opinión de clasificación."""

from __future__ import annotations

import json
import re
from collections import Counter
from decimal import Decimal, InvalidOperation
from typing import Literal

from pydantic import BaseModel

from ..domain.catalog import Catalog
from ..domain.diff import ALERT_LABELS
from ..domain.models import AuditResponse, BudgetDiff, PreliminaryLine
from .ports import AIError, TextGenerator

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

SYSTEM_CHAT = (
    "Eres el asistente técnico de KipuBIM 5D (ingeniería de costos y auditoría BIM en Perú). "
    "Respondes preguntas del ingeniero usando EXCLUSIVAMENTE el bloque CONTEXTO_PROYECTO. "
    "Reglas: (1) responde en español claro y conciso (máximo 150 palabras); "
    "(2) usa solo las cifras exactas del contexto, nunca inventes montos ni metrados; "
    "(3) cuando menciones elementos o partidas, cita su código (ej. OE.2.3.2) o #ElementId y su norma si aparece; "
    "(4) si falta información (por ejemplo, no hay modelo 3D o falta v2), indica exactamente qué archivo cargar en Centro de datos."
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


class ChatAnswer(BaseModel):
    answer: str
    source: Literal["ai", "deterministic"]
    model: str | None = None
    verified: bool = True
    note: str | None = None
    suggestions: list[str] = []
    norm_citations: list[dict] = []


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
        if cands:
            options = [
                {"codigo": c.code, "partida": c.name, "unidad": catalog.apus[c.code].unit,
                 "norma": catalog.apus[c.code].norm_reference}
                for c in cands if c.code in catalog.apus
            ]
        else:
            # Si TF-IDF no encontró candidatas (no_match), se ofrece una lista acotada del catálogo.
            unit = (line.unit_raw or "").strip().lower()
            matching = [a for a in catalog.apus.values() if unit and a.unit.lower() == unit]
            pool = matching[:20] if matching else list(catalog.apus.values())[:25]
            options = [
                {"codigo": a.code, "partida": a.name, "unidad": a.unit, "norma": a.norm_reference}
                for a in pool
            ]
        if not options:
            return SecondOpinion(row=line.row, available=False, note="sin candidatas")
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

    def ask_project(self, question: str, context: dict, norm_citations: list[dict] | None = None) -> ChatAnswer:
        """Responde consultas sobre el proyecto con contexto estructurado + RAG de la Norma R.D. 073-2010."""
        citations = norm_citations or []
        enriched = dict(context)
        if citations:
            enriched["norma_tecnica_metrados"] = [
                {"seccion": c["section"], "titulo": c["title"], "pagina": c["page"], "extracto": c["excerpt"]}
                for c in citations
            ]
        suggestions = _chat_suggestions(context)
        fallback = _deterministic_chat(question, context, citations)
        if self.generator is None:
            return ChatAnswer(
                answer=fallback,
                source="deterministic",
                verified=True,
                note="Modo determinista local + RAG normativo. Configura GEMINI_API_KEY en backend/.env para activar Gemini.",
                suggestions=suggestions,
                norm_citations=citations,
            )
        ctx_txt = json.dumps(enriched, ensure_ascii=False, indent=1)
        prompt = f"PREGUNTA DEL INGENIERO:\n{question.strip()}\n\nCONTEXTO_PROYECTO:\n{ctx_txt}"
        try:
            text = self.generator.generate(SYSTEM_CHAT, prompt).strip()
        except AIError as exc:
            return ChatAnswer(
                answer=fallback,
                source="deterministic",
                model=self.model,
                verified=True,
                note=f"Gemini no disponible ({exc}); respuesta generada con datos locales.",
                suggestions=suggestions,
                norm_citations=citations,
            )
        extra = unverified_numbers(text, ctx_txt)
        note = (
            "Respondido por Gemini con cifras verificadas y citas de la Norma R.D. 073-2010."
            if not extra
            else f"Respondido por Gemini (revisa las cifras no literales: {', '.join(extra[:4])})."
        )
        return ChatAnswer(
            answer=text,
            source="ai",
            model=self.model,
            verified=not extra,
            note=note,
            suggestions=suggestions,
            norm_citations=citations,
        )

    def risk_report(self, risk_facts: dict, fallback: str) -> AIText:
        return self._report(
            "Redacta un dictamen ejecutivo de gestión de riesgos presupuestales: explica la contingencia "
            "recomendada (P80), el escenario crítico (P95) y qué familias de insumos requieren compra anticipada o cobertura.",
            risk_facts,
            fallback,
        )


def _chat_suggestions(context: dict) -> list[str]:
    has_model = bool(context.get("versiones"))
    if not has_model:
        return [
            "¿Qué archivos faltan cargar en este proyecto?",
            "¿Cuántas líneas tiene mi Excel preliminar?",
            "¿Qué APUs están cargados en el catálogo?",
        ]
    out = [
        "¿Cuáles son las alertas más críticas y su impacto?",
        "Resume las partidas más costosas del presupuesto",
    ]
    if len(context.get("versiones", [])) >= 2:
        out.append("¿Por qué varió el presupuesto entre versiones?")
    elif context.get("preliminar", {}).get("pendientes", 0) > 0:
        out.append("¿Qué líneas del Excel preliminar requieren revisión?")
    else:
        out.append("¿Qué partidas fantasma se detectaron?")
    return out


def _deterministic_chat(question: str, context: dict, citations: list[dict] | None = None) -> str:
    q = question.lower()
    versions = context.get("versiones", [])
    cad = context.get("cad", {})
    prelim = context.get("preliminar", {})
    control = context.get("control", {})
    audit = context.get("auditoria")
    diff = context.get("cambios")

    if citations and any(k in q for k in ("norma", "reglamento", "metrado", "medicion", "medición", "encofrado", "tarrajeo", "vano", "oe.")):
        top = citations[0]
        return (
            f"Según la Norma Técnica de Metrados (R.D. 073-2010/VIVIENDA), sección {top['section']} "
            f"«{top['title']}» (pág. {top['page']}): {top['excerpt'][:320]}"
        )

    if any(k in q for k in ("falta", "subi", "cargad", "estado", "archivo", "datos")):
        loaded = []
        missing = []
        (loaded if versions else missing).append(
            f"Modelo 3D ({', '.join(versions)})" if versions else "Modelo 3D (Revit o JSON)"
        )
        (loaded if cad.get("cargado") else missing).append(
            f"Plano DXF ({cad.get('elementos', 0)} elementos)" if cad.get("cargado") else "Plano DXF 2D"
        )
        (loaded if prelim.get("cargado") else missing).append(
            f"Excel preliminar ({prelim.get('filas', 0)} filas)" if prelim.get("cargado") else "Excel preliminar"
        )
        (loaded if control.get("cargado") else missing).append(
            f"Control S10 ({control.get('filas', 0)} filas)" if control.get("cargado") else "Presupuesto de control S10"
        )
        msg = f"Cargado actualmente: {', '.join(loaded) if loaded else 'ningún insumo todavía'}."
        if missing:
            msg += f" Falta cargar: {', '.join(missing)} en Centro de datos."
        return msg

    if any(k in q for k in ("preliminar", "excel", "revisi", "dudos", "confirm")):
        if not prelim.get("cargado"):
            return "Todavía no se ha cargado un Excel preliminar. Súbelo en Centro de datos → Paso 3."
        return (
            f"El Excel preliminar tiene {prelim['filas']} filas: "
            f"{prelim.get('aceptadas', 0)} aceptadas automáticamente, "
            f"{prelim.get('confirmadas', 0)} confirmadas por el ingeniero y "
            f"{prelim.get('pendientes', 0)} pendientes de revisión. Puedes revisarlas en Auditoría."
        )

    if any(k in q for k in ("cambio", "diff", "v1", "v2", "vari")):
        if not diff:
            return "Se necesitan al menos dos versiones del modelo 3D (v1 y v2) para analizar cambios."
        return (
            f"Entre {diff['de_version']} y {diff['a_version']} el presupuesto pasó de "
            f"{diff['total_antes']} a {diff['total_despues']} (variación {diff['variacion']}), "
            f"afectando a {diff['elementos_con_cambios']} elementos."
        )

    if any(k in q for k in ("alerta", "critic", "error", "duplic", "fantasma", "desfase")):
        if not audit:
            return "Aún no hay auditoría 3D porque falta sincronizar el modelo 3D (Revit o v1.json)."
        top = audit.get("alertas_principales", [])[:3]
        lines = "; ".join(f"[{a['id']}] {a['tipo']}: {a['mensaje']}" for a in top)
        return (
            f"Se detectaron {audit['alertas_totales']} alertas en {audit['version']} "
            f"({audit['requieren_revision_del_ingeniero']} requieren revisión). "
            f"Principales: {lines or 'ninguna alerta crítica'}."
        )

    if any(k in q for k in ("presupuesto", "costo", "total", "partida", "precio", "apu", "catalogo", "catálogo")):
        if not audit:
            return (
                f"El catálogo activo tiene {context.get('catalogo_apus', 0)} APUs, "
                "pero el presupuesto 5D requiere sincronizar un modelo 3D (Revit o JSON) en Centro de datos."
            )
        top_p = context.get("top_partidas", [])[:4]
        resumen = ", ".join(f"{p['codigo']} {p['partida']} ({p['parcial']})" for p in top_p)
        return f"Presupuesto total en {audit['version']}: {audit['total']}. Partidas principales: {resumen}."

    if not audit:
        return (
            f"Proyecto «{context.get('nombre')}»: aún no tiene modelo 3D sincronizado. "
            f"DXF: {'sí' if cad.get('cargado') else 'no'} · Excel preliminar: {'sí' if prelim.get('cargado') else 'no'} · "
            f"Control S10: {'sí' if control.get('cargado') else 'no'}. "
            "Sube v1.json o sincroniza desde Revit en Centro de datos para activar el presupuesto y la auditoría completa."
        )
    return (
        f"Proyecto «{context.get('nombre')}» ({audit['version']}): presupuesto total {audit['total']}, "
        f"{audit['alertas_totales']} alertas detectadas y {prelim.get('pendientes', 0)} líneas preliminares pendientes de confirmar."
    )
