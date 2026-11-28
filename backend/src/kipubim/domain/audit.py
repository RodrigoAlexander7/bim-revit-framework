"""Auditoría: cruza modelo 3D, plano 2D y presupuesto preliminar Excel.

Alertas (ver docs/arq/arquitectura-modulos.md §2):
* Duplicidades: elementos superpuestos en el modelo / partidas cobradas dos veces en el Excel.
* Desfases: metrado del Excel vs. metrado del modelo; plano 2D vs. modelo 3D.
* Partidas fantasma / omisiones: partidas que exige el modelo y no aparecen en el Excel.

La detección de omisiones depende del mapeo IA de las líneas del Excel a códigos: solo
cuentan las líneas ``accepted``/``confirmed``. Si una línea en revisión podría cubrir la
partida faltante, la alerta se marca para revisión del ingeniero en lugar de afirmarse.
"""

from __future__ import annotations

from collections import defaultdict
from decimal import Decimal

from .catalog import Catalog
from .classifier import PartidaClassifier, normalize_unit
from .engine import money
from .models import Alert, Element, ModelBudget, PreliminaryLine, SyncPayload

QUANTITY_TOLERANCE_PCT = 5.0
DUPLICATE_IOU = 0.90
MATCH_2D3D_IOU = 0.50
GEOMETRY_TOLERANCE_PCT = 3.0
# Qué medida del plano se compara con el modelo en cada categoría. La altura de los muros
# en 2D es un parámetro del usuario (entrepiso), así que en muros solo se compara el largo;
# en columnas, la presencia y la posición (IoU en planta).
CAD_COMPARED_FIELDS: dict[str, tuple[str, ...]] = {
    "Walls": ("length_m",),
    "Floors": ("area_m2",),
    "Structural Columns": (),
}

_SEVERITY_ORDER = {"high": 0, "medium": 1, "low": 2}


# --------------------------------------------------------------------------- #
# Geometría
# --------------------------------------------------------------------------- #


def _iou(a: Element, b: Element, dims: int) -> float:
    ga, gb = a.geometry, b.geometry
    if not (ga.bbox_min and ga.bbox_max and gb.bbox_min and gb.bbox_max):
        return 0.0
    inter = vol_a = vol_b = 1.0
    for k in range(dims):
        lo = max(ga.bbox_min[k], gb.bbox_min[k])
        hi = min(ga.bbox_max[k], gb.bbox_max[k])
        inter *= max(0.0, hi - lo)
        vol_a *= max(0.0, ga.bbox_max[k] - ga.bbox_min[k])
        vol_b *= max(0.0, gb.bbox_max[k] - gb.bbox_min[k])
    union = vol_a + vol_b - inter
    return inter / union if union > 0 else 0.0


def _q(value: Decimal) -> str:
    return f"{value:,.2f}"


def _pct_diff(reference: float, value: float) -> float:
    if reference == 0:
        return 0.0 if value == 0 else 100.0
    return (value - reference) / reference * 100.0


# --------------------------------------------------------------------------- #
# Auditor
# --------------------------------------------------------------------------- #


class Auditor:
    def __init__(self, catalog: Catalog, classifier: PartidaClassifier):
        self.catalog = catalog
        self.classifier = classifier

    def run(
        self,
        payload: SyncPayload,
        budget: ModelBudget,
        preliminary: list[PreliminaryLine] | None = None,
        cad: SyncPayload | None = None,
    ) -> list[Alert]:
        alerts: list[Alert] = []
        alerts += self.duplicate_elements(payload, budget)
        alerts += self.element_classification(budget)
        if preliminary is not None:
            alerts += self.preliminary_integrity(preliminary)
            alerts += self.against_preliminary(budget, preliminary)
        if cad is not None:
            alerts += self.against_cad(payload, cad)
        alerts.sort(key=lambda a: (_SEVERITY_ORDER[a.severity], a.type, a.part_code or "", a.element_id or ""))
        for i, alert in enumerate(alerts, start=1):
            alert.id = f"ALT-{i:03d}"
        return alerts

    def audit_preliminary_only(self, preliminary: list[PreliminaryLine]) -> list[Alert]:
        """Auditoría independiente del Excel preliminar (5 reglas: duplicado, sin código, unidad, precio, aritmética)."""
        alerts = self.preliminary_integrity(preliminary)
        for line in preliminary:
            c = line.classification
            if c.status in ("review", "no_match"):
                alerts.append(
                    Alert(
                        id="",
                        type="classification_review",
                        severity="medium" if c.status == "no_match" else "low",
                        element_id=line.element_id,
                        element_ids=[line.element_id] if line.element_id else [],
                        part_code=c.code,
                        ai_confidence=c.confidence,
                        ai_evidence=c.evidence.model_dump() | {"excel_row": line.row},
                        requires_engineer_review=True,
                        message=(
                            f"Fila {line.row} del Excel «{line.description_raw}»: "
                            + (
                                f"posible {c.code} ({c.name}), confianza {c.confidence:.0%}."
                                if c.code
                                else "sin código de partida válido en el catálogo."
                            )
                        ),
                    )
                )
        alerts.sort(key=lambda a: (_SEVERITY_ORDER[a.severity], a.type, a.part_code or "", a.element_id or ""))
        for i, alert in enumerate(alerts, start=1):
            alert.id = f"ALT-{i:03d}"
        return alerts

    def preliminary_integrity(self, preliminary: list[PreliminaryLine]) -> list[Alert]:
        """Reglas de consistencia interna del presupuesto Excel (Desafío 3: duplicidad, unidad, P.U., aritmética)."""
        alerts: list[Alert] = []
        seen_elem_code: dict[tuple[str, str], list[PreliminaryLine]] = defaultdict(list)

        for line in preliminary:
            code = line.classification.code
            qty_val = line.quantity or Decimal("0")
            pu_val = line.unit_price_pen
            elem_ids = [line.element_id] if line.element_id else []

            if line.element_id and code:
                seen_elem_code[(line.element_id, code)].append(line)
            elif code and line.description_raw:
                seen_elem_code[(f"{line.description_raw.strip().lower()}@{qty_val}", code)].append(line)

            # A) Error aritmético: cantidad * PU != parcial declarado
            if pu_val is not None and line.declared_subtotal_pen is not None:
                expected_sub = money(qty_val * pu_val)
                diff_sub = abs(expected_sub - line.declared_subtotal_pen)
                if diff_sub > Decimal("0.05"):
                    alerts.append(
                        Alert(
                            id="",
                            type="arithmetic_error",
                            severity="high",
                            element_id=line.element_id,
                            element_ids=elem_ids,
                            part_code=code,
                            estimated_impact_pen=money(diff_sub),
                            ai_evidence={
                                "excel_row": line.row,
                                "quantity": str(qty_val),
                                "unit_price_pen": str(pu_val),
                                "expected_subtotal_pen": str(expected_sub),
                                "declared_subtotal_pen": str(line.declared_subtotal_pen),
                            },
                            message=(
                                f"Error aritmético en fila {line.row}"
                                f"{f' ({line.element_id})' if line.element_id else ''}: "
                                f"{_q(qty_val)} × S/ {pu_val:,.2f} = S/ {expected_sub:,.2f}, "
                                f"pero el Excel declara S/ {line.declared_subtotal_pen:,.2f}."
                            ),
                        )
                    )

            if not code or code not in self.catalog.apus:
                continue
            apu = self.catalog.apus[code]

            # B) Unidad declarada != unidad oficial del catálogo
            if line.unit_raw:
                u_row = normalize_unit(line.unit_raw)
                u_cat = normalize_unit(apu.unit)
                if u_row and u_cat and u_row != u_cat:
                    alerts.append(
                        Alert(
                            id="",
                            type="unit_mismatch",
                            severity="high",
                            element_id=line.element_id,
                            element_ids=elem_ids,
                            part_code=code,
                            norm_reference=apu.norm_reference,
                            ai_evidence={
                                "excel_row": line.row,
                                "excel_unit": line.unit_raw,
                                "catalog_unit": apu.unit,
                            },
                            message=(
                                f"Unidad incorrecta en fila {line.row}"
                                f"{f' ({line.element_id})' if line.element_id else ''} para {code} ({apu.name}): "
                                f"declarada «{line.unit_raw}», el catálogo exige «{apu.unit}»."
                            ),
                        )
                    )

            # C) Precio unitario atípico vs catálogo (> 5 % de diferencia)
            if pu_val is not None and apu.unit_price_pen > 0:
                p_diff = _pct_diff(float(apu.unit_price_pen), float(pu_val))
                if abs(p_diff) > 5.0:
                    impact = money(abs(pu_val - apu.unit_price_pen) * qty_val)
                    alerts.append(
                        Alert(
                            id="",
                            type="price_mismatch",
                            severity="high" if abs(p_diff) >= 25 else "medium",
                            element_id=line.element_id,
                            element_ids=elem_ids,
                            part_code=code,
                            norm_reference=apu.norm_reference,
                            estimated_impact_pen=impact,
                            ai_evidence={
                                "excel_row": line.row,
                                "excel_unit_price_pen": str(pu_val),
                                "catalog_unit_price_pen": str(apu.unit_price_pen),
                                "diff_pct": round(p_diff, 2),
                            },
                            message=(
                                f"Precio unitario atípico en fila {line.row}"
                                f"{f' ({line.element_id})' if line.element_id else ''} para {code} ({apu.name}): "
                                f"Excel S/ {pu_val:,.2f} vs. catálogo S/ {apu.unit_price_pen:,.2f} "
                                f"({p_diff:+.1f} %, impacto S/ {impact:,.2f})."
                            ),
                        )
                    )

        # D) Mismo elemento + misma partida (o misma descripción + cantidad) cobrados más de una vez
        for (_key_id, code), dup_rows in seen_elem_code.items():
            if len(dup_rows) < 2:
                continue
            apu = self.catalog.apus.get(code)
            extra_rows = dup_rows[1:]
            elem_id = dup_rows[0].element_id
            impact = money(
                sum(
                    (
                        (r.quantity or Decimal("0"))
                        * (r.unit_price_pen if r.unit_price_pen is not None else (apu.unit_price_pen if apu else Decimal("0")))
                        for r in extra_rows
                    ),
                    Decimal("0"),
                )
            )
            label = f"#{elem_id}" if elem_id else f"«{dup_rows[0].description_raw}»"
            alerts.append(
                Alert(
                    id="",
                    type="duplicate_charge",
                    severity="high",
                    element_id=elem_id,
                    element_ids=[elem_id] if elem_id else [],
                    part_code=code,
                    norm_reference=apu.norm_reference if apu else None,
                    estimated_impact_pen=impact,
                    ai_evidence={
                        "excel_rows": [r.row for r in dup_rows],
                        "element_id": elem_id,
                    },
                    message=(
                        f"Registro duplicado para {label} ({code}{f' {apu.name}' if apu else ''}): "
                        f"aparece {len(dup_rows)} veces en el Excel (filas {', '.join(str(r.row) for r in dup_rows)}), "
                        f"sobrecosto S/ {impact:,.2f}."
                    ),
                )
            )

        return alerts

    # -- modelo -------------------------------------------------------------- #

    def duplicate_elements(self, payload: SyncPayload, budget: ModelBudget) -> list[Alert]:
        cost = budget.subtotal_by_element()
        groups: dict[tuple[str, str | None], list[Element]] = defaultdict(list)
        for e in payload.elements:
            if e.source_type == "bim_3d":
                groups[(e.category, e.level)].append(e)
        alerts = []
        for elements in groups.values():
            for i, a in enumerate(elements):
                for b in elements[i + 1 :]:
                    iou = _iou(a, b, dims=3)
                    if iou >= DUPLICATE_IOU:
                        alerts.append(
                            Alert(
                                id="",
                                type="duplicate_element",
                                severity="high",
                                element_id=b.element_id,
                                element_ids=[a.element_id, b.element_id],
                                estimated_impact_pen=cost.get(b.element_id, Decimal("0")),
                                message=(
                                    f"Elementos #{a.element_id} y #{b.element_id} ({a.category}, "
                                    f"{a.level or 's/n'}) ocupan el mismo volumen "
                                    f"(superposición {iou:.0%}): metrado cobrado dos veces."
                                ),
                                ai_evidence={"method": "bbox_iou_3d", "iou": round(iou, 4),
                                             "threshold": DUPLICATE_IOU},
                            )
                        )
        return alerts

    def element_classification(self, budget: ModelBudget) -> list[Alert]:
        alerts = []
        for element_id, c in budget.element_classifications.items():
            if c.status == "accepted":
                # Informativa: la IA resolvió una familia mal nombrada; queda la evidencia.
                alerts.append(
                    Alert(
                        id="",
                        type="classification_review",
                        severity="low",
                        element_id=element_id,
                        element_ids=[element_id],
                        part_code=c.code,
                        ai_confidence=c.confidence,
                        ai_evidence=c.evidence.model_dump(),
                        message=(
                            f"Elemento #{element_id}: familia sin regla de categoría "
                            f"(«{c.evidence.normalized_text}») clasificada por IA como {c.code} "
                            f"({c.name}) con confianza {c.confidence:.0%}."
                        ),
                    )
                )
                continue
            alerts.append(
                Alert(
                    id="",
                    type="classification_review",
                    severity="medium",
                    element_id=element_id,
                    element_ids=[element_id],
                    part_code=c.code,
                    ai_confidence=c.confidence,
                    ai_evidence=c.evidence.model_dump(),
                    requires_engineer_review=True,
                    message=(
                        f"Elemento #{element_id}: familia sin regla de categoría; "
                        + (f"partida sugerida {c.code} ({c.name})" if c.code else "sin partida sugerida")
                        + f" con confianza {c.confidence:.0%}. Requiere aprobación del ingeniero."
                    ),
                )
            )
        for u in budget.unassigned:
            if u.element_id in budget.element_classifications:
                continue  # ya reportado arriba
            alerts.append(
                Alert(
                    id="",
                    type="classification_review",
                    severity="medium",
                    element_id=u.element_id,
                    element_ids=[u.element_id],
                    requires_engineer_review=True,
                    message=f"Elemento #{u.element_id} ({u.category}) no costeado: {u.reason}.",
                )
            )
        return alerts

    # -- Excel preliminar ---------------------------------------------------- #

    def against_preliminary(
        self, budget: ModelBudget, preliminary: list[PreliminaryLine]
    ) -> list[Alert]:
        alerts: list[Alert] = []
        model_qty = budget.quantity_by_code()
        model_cost = budget.subtotal_by_code()
        elements_by_code: dict[str, list[str]] = defaultdict(list)
        origin_by_code: dict[str, str] = {}
        for line in budget.lines:
            if line.element_id not in elements_by_code[line.code]:
                elements_by_code[line.code].append(line.element_id)
            # "modeled" prevalece si la partida aparece con ambos orígenes.
            if origin_by_code.get(line.code) != "modeled":
                origin_by_code[line.code] = line.origin

        settled = [l for l in preliminary if l.classification.status in ("accepted", "confirmed")]
        pending = [l for l in preliminary if l.classification.status in ("review", "no_match")]
        excel_rows: dict[str, list[PreliminaryLine]] = defaultdict(list)
        for line in settled:
            excel_rows[line.classification.code].append(line)  # type: ignore[index]

        # 1) Líneas que la IA no pudo mapear con seguridad.
        for line in pending:
            c = line.classification
            alerts.append(
                Alert(
                    id="",
                    type="classification_review",
                    severity="low" if c.status == "review" else "medium",
                    part_code=c.code,
                    ai_confidence=c.confidence,
                    ai_evidence=c.evidence.model_dump() | {"excel_row": line.row},
                    requires_engineer_review=True,
                    message=(
                        f"Fila {line.row} del Excel «{line.description_raw}»: "
                        + (
                            f"posible {c.code} ({c.name}), confianza {c.confidence:.0%}."
                            if c.code
                            else "sin correspondencia en el catálogo (¿partida fuera de alcance?)."
                        )
                    ),
                )
            )

        # 2) Partidas que exige el modelo y no están en el Excel (fantasma / omisión).
        # Las líneas ya aceptadas pertenecen con margen suficiente a otra partida; solo las
        # pendientes podrían cubrir la faltante. Confianza de ausencia = 1 − similitud de la
        # línea pendiente más parecida.
        missing = [code for code in model_qty if code not in excel_rows]
        th = self.classifier.thresholds
        sims = (
            self.classifier.similarity_matrix([l.description_raw for l in pending])
            if pending and missing
            else None
        )
        for code in missing:
            apu = self.catalog.get(code)
            closest = None
            if sims is not None:
                col = sims[:, self.classifier.code_column(code)]
                j = int(col.argmax())
                closest = (pending[j], float(col[j]))
            ambiguous = closest is not None and closest[1] >= th.tau_min
            is_ghost = origin_by_code[code] == "ghost"
            evidence = {
                "method": "absence_check",
                "closest_pending_row": closest[0].row if closest else None,
                "closest_pending_text": closest[0].description_raw if closest else None,
                "closest_similarity": round(closest[1], 4) if closest else 0.0,
                "thresholds": th.model_dump(),
            }
            suffix = "."
            if ambiguous:
                suffix = (
                    f"; la fila {closest[0].row} «{closest[0].description_raw}» podría "
                    "corresponder y está pendiente de revisión."
                )
            alerts.append(
                Alert(
                    id="",
                    type="ghost_item" if is_ghost else "omission",
                    severity="medium" if ambiguous else "high",
                    element_id=elements_by_code[code][0],
                    element_ids=elements_by_code[code],
                    part_code=code,
                    norm_reference=apu.norm_reference,
                    ai_confidence=round(1.0 - (closest[1] if closest else 0.0), 4),
                    ai_evidence=evidence,
                    requires_engineer_review=ambiguous,
                    estimated_impact_pen=model_cost[code],
                    message=(
                        f"{'Partida fantasma' if is_ghost else 'Omisión'}: el modelo exige "
                        f"{code} {apu.name} ({_q(model_qty[code])} {apu.unit}, "
                        f"S/ {model_cost[code]:,}) y el Excel no la incluye{suffix}"
                    ),
                )
            )

        # 3) Partidas del Excel: duplicadas, desfasadas o sin respaldo en el modelo.
        for code, rows in excel_rows.items():
            apu = self.catalog.get(code)
            excel_qty = sum((r.quantity or Decimal("0") for r in rows), Decimal("0"))
            evidence = {
                "excel_rows": [r.row for r in rows],
                "excel_quantity": str(excel_qty),
                "classification_confidence": [r.classification.confidence for r in rows],
            }
            if code not in model_qty:
                alerts.append(
                    Alert(
                        id="",
                        type="unsupported_item",
                        severity="low",
                        part_code=code,
                        norm_reference=apu.norm_reference,
                        ai_evidence=evidence,
                        message=(
                            f"El Excel cobra {code} {apu.name} ({_q(excel_qty)} {apu.unit}) sin elementos "
                            "que lo respalden en el modelo 3D."
                        ),
                    )
                )
                continue
            mq = model_qty[code]
            diff_pct = _pct_diff(float(mq), float(excel_qty))
            evidence |= {"model_quantity": str(mq), "diff_pct": round(diff_pct, 2),
                         "tolerance_pct": QUANTITY_TOLERANCE_PCT}
            unit_price = apu.unit_price_pen
            impact = money(abs(excel_qty - mq) * unit_price)
            row_qtys = [r.quantity or Decimal("0") for r in rows]
            is_double = len(rows) >= 2 and any(
                abs(_pct_diff(float(mq), float(q))) <= QUANTITY_TOLERANCE_PCT for q in row_qtys
            ) and diff_pct > QUANTITY_TOLERANCE_PCT
            if is_double:
                alerts.append(
                    Alert(
                        id="",
                        type="duplicate_charge",
                        severity="high",
                        element_ids=elements_by_code[code],
                        part_code=code,
                        norm_reference=apu.norm_reference,
                        ai_evidence=evidence,
                        estimated_impact_pen=impact,
                        message=(
                            f"{code} {apu.name} aparece {len(rows)} veces en el Excel (filas "
                            f"{', '.join(str(r.row) for r in rows)}) por {_q(excel_qty)} {apu.unit}; "
                            f"el modelo solo justifica {_q(mq)} {apu.unit}."
                        ),
                    )
                )
            elif abs(diff_pct) > QUANTITY_TOLERANCE_PCT:
                alerts.append(
                    Alert(
                        id="",
                        type="quantity_mismatch",
                        severity="high" if abs(diff_pct) > 20 else "medium",
                        element_ids=elements_by_code[code],
                        part_code=code,
                        norm_reference=apu.norm_reference,
                        ai_evidence=evidence,
                        estimated_impact_pen=impact,
                        message=(
                            f"Desfase de metrado en {code} {apu.name}: Excel {_q(excel_qty)} vs. modelo "
                            f"{_q(mq)} {apu.unit} ({diff_pct:+.1f} %)."
                        ),
                    )
                )
        return alerts

    # -- plano 2D ------------------------------------------------------------ #

    def against_cad(self, payload: SyncPayload, cad: SyncPayload) -> list[Alert]:
        alerts: list[Alert] = []
        bim = [e for e in payload.elements if e.source_type == "bim_3d"]
        cad_elements = [e for e in cad.elements]
        # Solo se exige presencia en 2D para las categorías y niveles que cubre el plano.
        cad_scope = {(e.category, e.level) for e in cad_elements}
        matched_bim: set[str] = set()

        for c in cad_elements:
            candidates = [
                (b, _iou(c, b, dims=2))
                for b in bim
                if b.category == c.category
                and (c.level is None or b.level == c.level)
                and b.element_id not in matched_bim
            ]
            candidates = [(b, iou) for b, iou in candidates if iou >= MATCH_2D3D_IOU]
            if not candidates:
                alerts.append(
                    Alert(
                        id="",
                        type="missing_in_3d",
                        severity="high",
                        element_id=c.element_id,
                        message=(
                            f"El plano 2D tiene {c.category} «{c.element_id}» "
                            f"(capa {c.parameters.get('layer', 's/n')}) sin elemento equivalente en el modelo 3D."
                        ),
                        ai_evidence={"method": "bbox_iou_planta", "threshold": MATCH_2D3D_IOU},
                    )
                )
                continue
            best, iou = max(candidates, key=lambda t: t[1])
            matched_bim.add(best.element_id)
            for field in CAD_COMPARED_FIELDS.get(c.category, ("length_m", "area_m2")):
                v2d = getattr(c.geometry, field)
                v3d = getattr(best.geometry, field)
                if v2d is None or v3d is None:
                    continue
                diff = _pct_diff(v3d, v2d)
                if abs(diff) > GEOMETRY_TOLERANCE_PCT:
                    alerts.append(
                        Alert(
                            id="",
                            type="mismatch_2d3d",
                            severity="high",
                            element_id=best.element_id,
                            element_ids=[best.element_id],
                            message=(
                                f"Desfase 2D/3D en {best.category} #{best.element_id}: "
                                f"{field} plano={v2d:.2f} vs. modelo={v3d:.2f} ({diff:+.1f} %)."
                            ),
                            ai_evidence={
                                "method": "bbox_iou_planta", "iou": round(iou, 4),
                                "cad_element": c.element_id, "field": field,
                                "tolerance_pct": GEOMETRY_TOLERANCE_PCT,
                            },
                        )
                    )
                    break

        for b in bim:
            in_scope = (b.category, b.level) in cad_scope or (b.category, None) in cad_scope
            if in_scope and b.element_id not in matched_bim:
                alerts.append(
                    Alert(
                        id="",
                        type="missing_in_2d",
                        severity="medium",
                        element_id=b.element_id,
                        element_ids=[b.element_id],
                        message=(
                            f"{b.category} #{b.element_id} ({b.level or 's/n'}) está en el modelo 3D "
                            "pero no en el plano 2D."
                        ),
                    )
                )
        return alerts
