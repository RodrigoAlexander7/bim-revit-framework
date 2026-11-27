"""Calibración y evaluación del clasificador sobre un set etiquetado por Civil.

Responde con datos a "¿de dónde sale el 94 % de confianza?":

    uv run kipubim-eval                       # set de ejemplo
    uv run kipubim-eval --labeled data/labeled_descriptions.csv --target-precision 0.95

Métricas por par de umbrales (tau_sim, tau_margin):
* precisión  = aciertos entre las clasificaciones aceptadas automáticamente
* cobertura  = aceptadas / total (el resto va a revisión del ingeniero)
* top-3      = % de casos en revisión cuya respuesta correcta está entre las 3 candidatas
"""

from __future__ import annotations

from dataclasses import asdict, dataclass

import numpy as np

from .catalog import Catalog
from .classifier import DEFAULT_THRESHOLDS, PartidaClassifier, normalize_unit
from .models import Thresholds


@dataclass(frozen=True)
class LabeledExample:
    description: str
    unit: str | None
    code: str


@dataclass(frozen=True)
class Metrics:
    tau_sim: float
    tau_margin: float
    n: int
    accepted: int
    accepted_correct: int
    precision: float | None
    coverage: float
    review_top3_recall: float | None
    top1_accuracy: float


def _signals(clf: PartidaClassifier, examples: list[LabeledExample]):
    """Señales crudas (independientes de los umbrales) para cada ejemplo."""
    sims = clf.similarity_matrix([e.description for e in examples])
    out = []
    for i, ex in enumerate(examples):
        order = np.argsort(-sims[i], kind="stable")
        top3 = [clf.codes[j] for j in order[:3]]
        s1, s2 = float(sims[i, order[0]]), float(sims[i, order[1]])
        unit_ok = True
        if ex.unit:
            unit_ok = normalize_unit(ex.unit) == normalize_unit(clf.catalog.apus[top3[0]].unit)
        out.append((s1, s1 - s2, top3, unit_ok, ex.code))
    return out


def metrics_for(signals, tau_sim: float, tau_margin: float) -> Metrics:
    n = len(signals)
    accepted = correct = review = review_hit = top1 = 0
    for s1, margin, top3, unit_ok, truth in signals:
        top1 += top3[0] == truth
        if s1 >= tau_sim and margin >= tau_margin and unit_ok:
            accepted += 1
            correct += top3[0] == truth
        else:
            review += 1
            review_hit += truth in top3
    return Metrics(
        tau_sim=round(tau_sim, 2),
        tau_margin=round(tau_margin, 2),
        n=n,
        accepted=accepted,
        accepted_correct=correct,
        precision=round(correct / accepted, 4) if accepted else None,
        coverage=round(accepted / n, 4) if n else 0.0,
        review_top3_recall=round(review_hit / review, 4) if review else None,
        top1_accuracy=round(top1 / n, 4) if n else 0.0,
    )


def calibrate(
    signals, target_precision: float = 0.95, min_margin: float = 0.05
) -> tuple[Metrics | None, list[Metrics]]:
    """Busca los umbrales con mayor cobertura que cumplan la precisión objetivo.

    ``min_margin`` mantiene siempre una guarda contra la ambigüedad (ej. encofrado de
    vigas vs. de columnas), aunque el set de validación sea pequeño.
    """
    grid: list[Metrics] = []
    for tau_sim in np.arange(0.30, 0.96, 0.05):
        for tau_margin in np.arange(min_margin, 0.41, 0.05):
            grid.append(metrics_for(signals, float(tau_sim), float(tau_margin)))
    feasible = [m for m in grid if m.precision is not None and m.precision >= target_precision]
    # Mayor cobertura; a igual cobertura, umbrales más exigentes (más conservador).
    best = max(feasible, key=lambda m: (m.coverage, m.tau_sim, m.tau_margin), default=None)
    return best, grid


def evaluate_classifier(
    catalog: Catalog,
    examples: list[LabeledExample],
    thresholds: Thresholds = DEFAULT_THRESHOLDS,
    target_precision: float = 0.95,
) -> dict:
    unknown = sorted({e.code for e in examples} - set(catalog.apus))
    if unknown:
        raise ValueError(f"códigos etiquetados que no existen en el catálogo: {unknown}")
    clf = PartidaClassifier(catalog, thresholds)
    signals = _signals(clf, examples)
    current = metrics_for(signals, thresholds.tau_sim, thresholds.tau_margin)
    best, _ = calibrate(signals, target_precision)
    errors = [
        {"description": e.description, "expected": e.code, "predicted_top3": s[2],
         "s1": round(s[0], 3), "margin": round(s[1], 3)}
        for e, s in zip(examples, signals)
        if s[2][0] != e.code
    ]
    return {
        "method": clf.embedder.method,
        "n_examples": len(examples),
        "current_thresholds": asdict(current),
        "target_precision": target_precision,
        "recommended_thresholds": asdict(best) if best else None,
        "top1_errors": errors,
    }
