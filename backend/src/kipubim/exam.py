"""Autoevaluación: ¿la auditoría encuentra los errores que el equipo sembró a propósito?

La pestaña «Errores sembrados» es el examen con sus respuestas. Este módulo cruza cada
error esperado con las alertas reales y dice si se detectó, con qué alerta y si el
impacto coincide. Sirve para ensayar la demo y como prueba automática.
"""

from __future__ import annotations

from decimal import Decimal

from pydantic import BaseModel

from .models import Alert, AuditResponse, SeededError

# Tipo de error sembrado → tipos de alerta que lo cubren.
EXPECTED_ALERTS: dict[str, tuple[str, ...]] = {
    "duplicate": ("duplicate_element", "duplicate_charge"),
    "mismatch_2d_3d": ("mismatch_2d3d", "missing_in_3d", "missing_in_2d"),
    "ghost_item": ("ghost_item", "omission"),
    "misclassified": ("classification_review",),
}
IMPACT_TOLERANCE_PCT = 5.0


class ExamItem(BaseModel):
    seeded: SeededError
    detected: bool
    alert_id: str | None = None
    alert_type: str | None = None
    alert_message: str | None = None
    detected_impact_pen: Decimal | None = None
    impact_matches: bool | None = None


class ExamResult(BaseModel):
    project_id: str
    version: str
    total: int
    detected: int
    items: list[ExamItem]


def _ids(alert: Alert) -> set[str]:
    ids = set(alert.element_ids)
    if alert.element_id:
        ids.add(alert.element_id)
    return ids


def _matches(err: SeededError, alert: Alert) -> bool:
    if alert.type not in EXPECTED_ALERTS.get(err.type, ()):
        return False
    if err.element_id:
        wanted = {err.element_id, f"DXF-{err.element_id}"}
        if wanted & _ids(alert):
            return True
        # Una omisión en el Excel se identifica por la partida, no por el elemento.
        return bool(err.part_code and alert.part_code == err.part_code)
    if err.part_code:
        return alert.part_code == err.part_code
    return True


def run_exam(audit: AuditResponse, seeded: list[SeededError]) -> ExamResult:
    items: list[ExamItem] = []
    for err in (e for e in seeded if e.version == audit.version):
        alert = next((a for a in audit.alerts if _matches(err, a)), None)
        item = ExamItem(seeded=err, detected=alert is not None)
        if alert:
            item.alert_id, item.alert_type, item.alert_message = alert.id, alert.type, alert.message
            item.detected_impact_pen = alert.estimated_impact_pen
            if err.expected_impact_pen and alert.estimated_impact_pen is not None:
                ref = err.expected_impact_pen
                diff = abs(alert.estimated_impact_pen - ref) / ref * 100 if ref else Decimal(0)
                item.impact_matches = diff <= Decimal(str(IMPACT_TOLERANCE_PCT))
        items.append(item)
    return ExamResult(project_id=audit.project_id, version=audit.version, total=len(items),
                      detected=sum(i.detected for i in items), items=items)
