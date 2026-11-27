"""
Convierte el libro de datos del equipo (.xlsx descargado de Google Sheets) al contrato.

Uso (desde backend/):
    uv run kipubim-convertir datos/entregas/archivo.xlsx [--salida data/]

Escribe en la carpeta de salida:
* ``apus_arequipa.json``: catálogo para el motor (``KIPUBIM_CATALOG``).
* ``labeled_descriptions.csv``: set etiquetado para calibrar el clasificador.
* ``team_data.json``: escenarios, KPIs, supuestos y errores sembrados.

Si el validador encuentra errores, no se convierte nada: un catálogo a medias
produciría números incorrectos sin avisar.
"""

from __future__ import annotations

import argparse
import csv
import json
import sys
from decimal import Decimal
from pathlib import Path
from typing import BinaryIO

from openpyxl import load_workbook

from ...domain.models import (
    APU,
    AppliesTo,
    APUComponents,
    Assumption,
    GhostDependency,
    Kpi,
    LabeledDescription,
    Scenario,
    SeededError,
    TeamData,
)
from . import formato as F
from .validar import Reporte, leer, validar


class DatosInvalidos(ValueError):
    def __init__(self, reporte: Reporte):
        self.reporte = reporte
        super().__init__(f"el libro tiene {reporte.total_errores} error(es)")


def _txt(v: object) -> str | None:
    return None if v is None else str(v).strip() or None


def _dec(v: float | None) -> Decimal:
    return Decimal(str(round(v or 0.0, 2)))


def _formula(base: str, factor: float) -> str:
    var = F.BASES[base]
    if var == "1":
        return f"{factor:g}"
    return var if factor == 1 else f"{var} * {factor:g}"


def _partes(v: object) -> list[str]:
    return [p.strip() for p in str(v).split(";") if p.strip()] if v else []


def _filas(wb, hoja: F.Hoja) -> list[dict]:
    return [f for _, f in leer(wb, hoja, Reporte())]


def construir_catalogo(wb) -> list[APU]:
    apus = {str(f["codigo"]): f for f in _filas(wb, F.APUS)}
    fantasmas = _filas(wb, F.FANTASMAS)
    mapeo = _filas(wb, F.MAPEO)

    out: list[APU] = []
    for code, f in apus.items():
        ghosts = [
            GhostDependency(
                code=str(g["fantasma"]),
                name=str(apus[str(g["fantasma"])]["nombre"]),
                unit=str(apus[str(g["fantasma"])]["unidad"]),
                formula=_formula(g["base"], g["factor"]),
                condition=F.CONDICIONES.get(g["condicion"]) if g["condicion"] else None,
                assumption=_txt(g["justificacion"]),
            )
            for g in fantasmas
            if str(g["padre"]) == code
        ]
        reglas = [m for m in mapeo if str(m["partida"]) == code]
        applies_to = quantity_formula = None
        if reglas:
            categorias = list(dict.fromkeys(F.CATEGORIAS_REVIT[m["categoria"]] for m in reglas))
            # Una fila sin filtro acepta cualquier material: no se agregan palabras clave.
            keywords: list[str] = []
            if all(m["filtro"] for m in reglas):
                keywords = list(dict.fromkeys(k for m in reglas for k in _partes(m["filtro"])))
            applies_to = AppliesTo(categories=categorias, material_keywords=keywords)
            quantity_formula = _formula(reglas[0]["base"], reglas[0]["factor"] or 1)
        comps = APUComponents(
            mano_obra_pen=_dec(f["mano_obra"]),
            materiales_pen=_dec(f["materiales"]),
            equipos_pen=_dec(f["equipos"]),
        )
        out.append(
            APU(
                code=code,
                name=str(f["nombre"]),
                unit=str(f["unidad"]),
                source=str(f["fuente"]) + (f" ({f['fecha']})" if f["fecha"] else ""),
                unit_price_pen=comps.mano_obra_pen + comps.materiales_pen + comps.equipos_pen,
                waste_factor_pct=float(f["merma"] or 0.0),
                labor_hours_per_unit=float(f["hh"] or 0.0),
                components=comps,
                norm_reference=_txt(f["norma"]),
                aliases=_partes(f["alias"]),
                quantity_formula=quantity_formula,
                applies_to=applies_to,
                ghost_dependencies=ghosts,
            )
        )
    return out


def construir_equipo(wb, fuente: str) -> TeamData:
    escenarios = [
        Scenario(
            id=str(f["id"]),
            name=str(f["nombre"]),
            kind=F.TIPOS_ESCENARIO[f["tipo"]],
            part_code=str(f["partida"]),
            component=F.COMPONENTES.get(f["componente"]) if f["componente"] else None,
            change_pct=f["variacion"],
            alternative_code=_txt(f["alternativa"]),
            assumption=str(f["supuesto"]),
            source=str(f["fuente"]),
        )
        for f in _filas(wb, F.ESCENARIOS)
    ]
    errores = [
        SeededError(
            id=str(f["id"]),
            version=str(f["version"]),
            type=F.TIPOS_ERROR[f["tipo"]],
            where=str(f["donde"]),
            element_id=_txt(str(f["element_id"]).removesuffix(".0") if f["element_id"] else None),
            layer=_txt(f["capa"]),
            part_code=_txt(f["partida"]),
            description=str(f["descripcion"]),
            expected=str(f["esperado"]),
            expected_impact_pen=_dec(f["impacto"]) if f["impacto"] is not None else None,
            calculation=_txt(f["calculo"]),
        )
        for f in _filas(wb, F.ERRORES)
    ]
    return TeamData(
        source_file=fuente,
        catalog=construir_catalogo(wb),
        labeled_descriptions=[
            LabeledDescription(description=str(f["descripcion"]), unit=_txt(f["unidad"]),
                               code=str(f["codigo"]))
            for f in _filas(wb, F.DESCRIPCIONES)
        ],
        scenarios=escenarios,
        kpis=[
            Kpi(name=str(f["kpi"]), measures=str(f["que_mide"]), how=str(f["calculo"]),
                unit=_txt(f["unidad"]), source=str(f["fuente"]))
            for f in _filas(wb, F.KPIS)
        ],
        no_bim_assumptions=[
            Assumption(name=str(f["supuesto"]), value=float(f["valor"]), unit=str(f["unidad"]),
                       source=str(f["fuente"]))
            for f in _filas(wb, F.NO_BIM)
        ],
        seeded_errors=errores,
    )


def convertir(fuente: Path | BinaryIO, nombre: str | None = None) -> tuple[TeamData, Reporte]:
    """Valida y convierte. Lanza ``DatosInvalidos`` si hay errores (❌)."""
    reporte = validar(fuente)
    if reporte.total_errores:
        raise DatosInvalidos(reporte)
    if hasattr(fuente, "seek"):
        fuente.seek(0)
    wb = load_workbook(fuente)
    return construir_equipo(wb, nombre or getattr(fuente, "name", "libro.xlsx")), reporte


def escribir(datos: TeamData, salida: Path) -> list[Path]:
    salida.mkdir(parents=True, exist_ok=True)
    catalogo = salida / "apus_arequipa.json"
    catalogo.write_text(
        json.dumps(
            {
                "_origen": f"Convertido desde {datos.source_file} (libro del equipo).",
                "apus": [a.model_dump(mode="json", exclude_none=True) for a in datos.catalog],
            },
            ensure_ascii=False, indent=2,
        ),
        encoding="utf-8",
    )
    etiquetas = salida / "labeled_descriptions.csv"
    with etiquetas.open("w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["description", "unit", "code"])
        for d in datos.labeled_descriptions:
            w.writerow([d.description, d.unit or "", d.code])
    equipo = salida / "team_data.json"
    equipo.write_text(
        datos.model_dump_json(indent=2, exclude={"catalog", "labeled_descriptions"}),
        encoding="utf-8",
    )
    return [catalogo, etiquetas, equipo]


def main() -> int:
    p = argparse.ArgumentParser(description="Convierte el libro del equipo al contrato JSON.")
    p.add_argument("archivo", type=Path)
    p.add_argument("--salida", type=Path, default=Path(__file__).resolve().parents[4] / "data")
    args = p.parse_args()
    try:
        datos, reporte = convertir(args.archivo)
    except DatosInvalidos as exc:
        exc.reporte.imprimir()
        print(f"\nNo se convirtió nada: {exc}. Corrige los ❌ y vuelve a intentar.")
        return 1
    for ruta in escribir(datos, args.salida):
        print(f"✔ {ruta}")
    print(f"{len(datos.catalog)} partidas, {len(datos.scenarios)} escenarios, "
          f"{len(datos.labeled_descriptions)} descripciones etiquetadas "
          f"({reporte.total_avisos} aviso(s) del validador).")
    return 0


if __name__ == "__main__":
    sys.exit(main())
