"""Camino inverso: catálogo JSON → filas del libro del equipo.

Sirve para dos cosas:
* generar un libro de ejemplo lleno (mocks coherentes con el edificio sintético);
* la prueba de ida y vuelta del conversor: catálogo → libro → conversor → mismo catálogo.
"""

from __future__ import annotations

import ast

from ...domain.formulas import evaluate
from ...domain.models import APU
from . import formato as F

_LABEL_DE_BASE = {v: k for k, v in F.BASES.items()}
_LABEL_DE_CATEGORIA = {v: k for k, v in F.CATEGORIAS_REVIT.items()}
_LABEL_DE_CONDICION = {v: k for k, v in F.CONDICIONES.items() if v}


class FormulaNoExportable(ValueError):
    pass


def base_y_factor(formula: str) -> tuple[str, float]:
    """``"volume_m3 * 1.3 * 1.25"`` → ``("volumen (m3)", 1.625)``. Solo fórmulas lineales."""
    nombres = {n.id for n in ast.walk(ast.parse(formula, mode="eval")) if isinstance(n, ast.Name)}
    if not nombres:
        return _LABEL_DE_BASE["1"], evaluate(formula, {})
    if len(nombres) != 1 or (var := nombres.pop()) not in _LABEL_DE_BASE:
        raise FormulaNoExportable(f"la fórmula {formula!r} no es «medida × factor»")
    factor = evaluate(formula, {var: 1.0})
    if abs(evaluate(formula, {var: 2.0}) - 2 * factor) > 1e-9:
        raise FormulaNoExportable(f"la fórmula {formula!r} no es lineal")
    return _LABEL_DE_BASE[var], round(factor, 6)


def filas_catalogo(apus: list[APU]) -> dict[F.Hoja, list[dict]]:
    apu_rows, ghost_rows, map_rows = [], [], []
    for a in apus:
        fuente, _, fecha = a.source.partition(" (")
        apu_rows.append({
            "codigo": a.code, "nombre": a.name, "unidad": a.unit,
            "mano_obra": float(a.components.mano_obra_pen),
            "materiales": float(a.components.materiales_pen),
            "equipos": float(a.components.equipos_pen),
            "merma": a.waste_factor_pct, "hh": a.labor_hours_per_unit,
            "fuente": fuente, "fecha": fecha.rstrip(")") or None,
            "norma": a.norm_reference, "alias": "; ".join(a.aliases) or None,
        })
        for g in a.ghost_dependencies:
            base, factor = base_y_factor(g.formula)
            ghost_rows.append({
                "padre": a.code, "fantasma": g.code, "base": base, "factor": factor,
                "condicion": _LABEL_DE_CONDICION.get(g.condition) if g.condition else None,
                "justificacion": g.assumption,
            })
        if a.applies_to and a.quantity_formula:
            base, factor = base_y_factor(a.quantity_formula)
            filtro = "; ".join(a.applies_to.material_keywords) or None
            for cat in a.applies_to.categories:
                if cat in _LABEL_DE_CATEGORIA:  # los alias OST_* no van al libro
                    map_rows.append({"categoria": _LABEL_DE_CATEGORIA[cat], "filtro": filtro,
                                     "partida": a.code, "base": base,
                                     "factor": None if factor == 1 else factor})
    return {F.APUS: apu_rows, F.FANTASMAS: ghost_rows, F.MAPEO: map_rows}
