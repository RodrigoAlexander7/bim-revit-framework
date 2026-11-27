"""Catálogo de APUs (insumo de Civil) y sus reglas de consistencia.

La lectura desde archivo vive en ``infrastructure/catalog_file.py``; aquí solo se arma y
se **valida** el catálogo: fórmulas evaluables, condiciones conocidas y partidas fantasma
con APU propio. Un catálogo inconsistente falla temprano en vez de producir costos
equivocados.
"""

from __future__ import annotations

from collections.abc import Iterable

from pydantic import BaseModel, TypeAdapter

from .formulas import CONDITIONS, FormulaError, evaluate
from .models import APU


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


def build_catalog(items: Iterable[dict | APU], source_file: str) -> Catalog:
    apus = TypeAdapter(list[APU]).validate_python(list(items))
    catalog = Catalog(source_file=source_file, apus={})
    for apu in apus:
        if apu.code in catalog.apus:
            raise CatalogError(f"código duplicado en el catálogo: {apu.code}")
        catalog.apus[apu.code] = apu
    validate_catalog(catalog)
    return catalog


def validate_catalog(catalog: Catalog) -> None:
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
