"""Carga y validación del catálogo de APUs (insumo de Civil)."""

from __future__ import annotations

import json
from pathlib import Path

from pydantic import BaseModel, TypeAdapter

from .formulas import CONDITIONS, FormulaError, evaluate
from .models import APU

DEFAULT_CATALOG = Path(__file__).resolve().parents[2] / "data" / "apus_catalogo.sample.json"


class CatalogError(ValueError):
    pass


class Catalog(BaseModel):
    source_file: str
    apus: dict[str, APU]

    def get(self, code: str) -> APU:
        try:
            return self.apus[code]
        except KeyError as exc:
            raise CatalogError(f"código {code!r} no existe en el catálogo") from exc

    def base_apus(self) -> list[APU]:
        """Partidas que se asignan directamente a elementos (tienen regla o fórmula base)."""
        return [a for a in self.apus.values() if a.quantity_formula]


def load_catalog(path: str | Path = DEFAULT_CATALOG) -> Catalog:
    path = Path(path)
    raw = json.loads(path.read_text(encoding="utf-8"))
    items = raw["apus"] if isinstance(raw, dict) else raw
    apus = TypeAdapter(list[APU]).validate_python(items)
    catalog = Catalog(source_file=str(path), apus={})
    for apu in apus:
        if apu.code in catalog.apus:
            raise CatalogError(f"código duplicado en el catálogo: {apu.code}")
        catalog.apus[apu.code] = apu
    _validate(catalog)
    return catalog


def _validate(catalog: Catalog) -> None:
    """Falla temprano si el catálogo tiene fórmulas, condiciones o referencias rotas."""
    probe = {
        "length_m": 1.0, "height_m": 1.0, "thickness_m": 1.0, "width_m": 1.0,
        "area_m2": 1.0, "lateral_area_m2": 1.0, "volume_m3": 1.0,
    }
    for apu in catalog.apus.values():
        formulas = [apu.quantity_formula] if apu.quantity_formula else []
        for dep in apu.ghost_dependencies:
            if dep.code not in catalog.apus:
                raise CatalogError(
                    f"{apu.code}: la partida fantasma {dep.code} no tiene APU propio en el catálogo"
                )
            if dep.condition is not None and dep.condition not in CONDITIONS:
                raise CatalogError(f"{apu.code}: condición desconocida {dep.condition!r}")
            formulas.append(dep.formula)
        for formula in formulas:
            try:
                evaluate(formula, probe)
            except FormulaError as exc:
                raise CatalogError(f"{apu.code}: {exc}") from exc
