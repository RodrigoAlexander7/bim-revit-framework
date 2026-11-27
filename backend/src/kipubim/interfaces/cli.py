"""Comandos de terminal.

    uv run kipubim-eval [--labeled data/labeled_descriptions.csv]   calibración del clasificador
    uv run kipubim-dxf plano.dxf [--nivel "Nivel 2"] [--altura 2.8]  revisar un DXF
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from ..domain.evaluation import evaluate_classifier
from ..infrastructure.catalog_file import DEFAULT_CATALOG, load_catalog
from ..infrastructure.dxf import read_dxf
from ..infrastructure.labeled_file import DEFAULT_LABELED, load_labeled


def _pct(value: float | None) -> str:
    return "n/a" if value is None else f"{value:.1%}"


def evaluate(argv: list[str] | None = None) -> None:
    """Responde con datos a «¿de dónde sale el 94 % de confianza?»."""
    parser = argparse.ArgumentParser(description=evaluate.__doc__)
    parser.add_argument("--catalog", default=str(DEFAULT_CATALOG))
    parser.add_argument("--labeled", default=str(DEFAULT_LABELED))
    parser.add_argument("--target-precision", type=float, default=0.95)
    args = parser.parse_args(argv)

    report = evaluate_classifier(load_catalog(args.catalog), load_labeled(args.labeled),
                                 target_precision=args.target_precision)
    cur = report["current_thresholds"]
    print(f"Método: {report['method']}  |  ejemplos etiquetados: {report['n_examples']}")
    print(f"Exactitud top-1 (sin umbrales): {cur['top1_accuracy']:.1%}")
    print(f"Umbrales actuales τ_sim={cur['tau_sim']} τ_margen={cur['tau_margin']}: "
          f"precisión={_pct(cur['precision'])} cobertura={cur['coverage']:.1%} "
          f"top-3 en revisión={_pct(cur['review_top3_recall'])}")
    rec = report["recommended_thresholds"]
    if rec:
        print(f"Recomendado (precisión ≥ {args.target_precision:.0%}): τ_sim={rec['tau_sim']} "
              f"τ_margen={rec['tau_margin']} → precisión={_pct(rec['precision'])} "
              f"cobertura={rec['coverage']:.1%}")
    else:
        print("Ningún par de umbrales alcanza la precisión objetivo: ampliar sinónimos.")
    if report["top1_errors"]:
        print("\nErrores top-1 (agregar sinónimos al catálogo):")
        print(json.dumps(report["top1_errors"], ensure_ascii=False, indent=2))


def check_dxf(argv: list[str] | None = None) -> int:
    """Revisa planos DXF con las reglas del equipo (docs/equipo/erick.md)."""
    p = argparse.ArgumentParser(description=check_dxf.__doc__)
    p.add_argument("archivos", nargs="+", type=Path)
    p.add_argument("--nivel", default="Nivel 1")
    p.add_argument("--altura", type=float, default=2.8, help="altura de entrepiso (m)")
    args = p.parse_args(argv)
    ok = True
    for path in args.archivos:
        _, rep = read_dxf(path, project_id="revision", level=args.nivel, height_m=args.altura)
        rep.print()
        ok &= rep.ok
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(check_dxf())
