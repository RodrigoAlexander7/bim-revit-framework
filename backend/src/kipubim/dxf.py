"""Lector de planos DXF (puente CAD → contrato) y revisor de reglas para el equipo.

Reglas (docs/equipo/erick.md):
* capas exactas ``MUROS``, ``COLUMNAS``, ``LOSAS``;
* cada elemento es una polilínea **cerrada** con su contorno en planta;
* un tramo recto de muro por polilínea; sin bloques; dibujo en metros;
* el (0,0) coincide con el del modelo Revit.

El mismo código lo usan la carga web, el plugin de AutoCAD (que exporta el dibujo a DXF y
lo sube) y el comando ``kipubim-dxf`` (revisión antes de entregar). Lo que no cumple las
reglas no se adivina: se informa con un mensaje que Erick puede entender.

    uv run kipubim-dxf plano.dxf
"""

from __future__ import annotations

import io
import math
import sys
from dataclasses import dataclass, field
from pathlib import Path

from .models import Element, Geometry, SyncPayload

LAYER_CATEGORY = {"MUROS": "Walls", "COLUMNAS": "Structural Columns", "LOSAS": "Floors"}
# $INSUNITS → metros por unidad de dibujo.
_UNITS = {0: (1.0, "sin unidades (se asume metros)"), 6: (1.0, "metros"),
          5: (0.01, "centímetros"), 4: (0.001, "milímetros"), 1: (0.0254, "pulgadas"),
          2: (0.3048, "pies")}
_RIGHT_ANGLE_TOL = math.radians(2.0)
_MIN_SIDE_M = 0.01


@dataclass
class DxfReport:
    file_name: str
    units: str = "metros"
    layers: dict[str, int] = field(default_factory=dict)
    elements: int = 0
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return not self.errors

    def as_dict(self) -> dict:
        return {"file_name": self.file_name, "units": self.units, "layers": self.layers,
                "elements": self.elements, "ok": self.ok, "errors": self.errors,
                "warnings": self.warnings}

    def print(self) -> None:
        print(f"━━ {self.file_name}  (unidades: {self.units})")
        for layer, n in sorted(self.layers.items()):
            print(f"  capa {layer}: {n} elemento(s)")
        for e in self.errors:
            print(f"  ❌ {e}")
        for w in self.warnings:
            print(f"  ⚠️  {w}")
        print("  ✅ Listo para cargar." if self.ok else "  Corrige los ❌ y vuelve a revisar.")


# --------------------------------------------------------------------------- #
# Geometría en planta
# --------------------------------------------------------------------------- #

Pt = tuple[float, float]


def _clean(points: list[Pt]) -> list[Pt]:
    out: list[Pt] = []
    for p in points:
        if not out or math.dist(p, out[-1]) > 1e-6:
            out.append(p)
    if len(out) > 1 and math.dist(out[0], out[-1]) <= 1e-6:
        out.pop()
    return out


def polygon_area(points: list[Pt]) -> float:
    n = len(points)
    return abs(sum(points[i][0] * points[(i + 1) % n][1] - points[(i + 1) % n][0] * points[i][1]
                   for i in range(n))) / 2


def polygon_perimeter(points: list[Pt]) -> float:
    n = len(points)
    return sum(math.dist(points[i], points[(i + 1) % n]) for i in range(n))


def rectangle_sides(points: list[Pt]) -> tuple[float, float] | None:
    """(lado largo, lado corto) si el contorno es un rectángulo (aunque esté girado)."""
    if len(points) != 4:
        return None
    sides = [math.dist(points[i], points[(i + 1) % 4]) for i in range(4)]
    if min(sides) < _MIN_SIDE_M:
        return None
    for i in range(4):
        a, b, c = points[i - 1], points[i], points[(i + 1) % 4]
        v1, v2 = (a[0] - b[0], a[1] - b[1]), (c[0] - b[0], c[1] - b[1])
        cos = (v1[0] * v2[0] + v1[1] * v2[1]) / (math.hypot(*v1) * math.hypot(*v2))
        if abs(math.acos(max(-1.0, min(1.0, cos))) - math.pi / 2) > _RIGHT_ANGLE_TOL:
            return None
    a, b = (sides[0] + sides[2]) / 2, (sides[1] + sides[3]) / 2
    return max(a, b), min(a, b)


# --------------------------------------------------------------------------- #
# Lectura
# --------------------------------------------------------------------------- #


def _vertices(entity) -> tuple[list[Pt], bool, bool]:
    """(puntos, cerrada, tiene_arcos)."""
    kind = entity.dxftype()
    if kind == "LWPOLYLINE":
        pts = [(float(x), float(y)) for x, y, *_ in entity.get_points("xyb")]
        bulges = any(abs(b) > 1e-9 for *_, b in entity.get_points("xyb"))
        closed = bool(entity.closed)
    else:  # POLYLINE 2D/3D
        pts = [(float(v.dxf.location.x), float(v.dxf.location.y)) for v in entity.vertices]
        bulges = any(abs(getattr(v.dxf, "bulge", 0) or 0) > 1e-9 for v in entity.vertices)
        closed = bool(entity.is_closed)
    if not closed and len(pts) > 2 and math.dist(pts[0], pts[-1]) <= 1e-6:
        closed = True
    return pts, closed, bulges


def read_dxf(
    data: bytes | str | Path,
    *,
    project_id: str,
    level: str,
    elevation_m: float = 0.0,
    height_m: float = 2.8,
    slab_thickness_m: float | None = None,
    version: str = "v1",
    file_name: str | None = None,
) -> tuple[SyncPayload, DxfReport]:
    """Convierte un DXF en un ``SyncPayload`` 2D (``source_type = cad_2d``) + reporte."""
    from ezdxf import recover  # import diferido: ezdxf es pesado y solo se usa aquí

    if isinstance(data, (str, Path)):
        file_name = file_name or Path(data).name
        data = Path(data).read_bytes()
    report = DxfReport(file_name=file_name or "plano.dxf")
    try:
        doc, auditor = recover.read(io.BytesIO(data))
    except Exception as exc:  # archivo dañado o no es DXF
        report.errors.append(f"no se pudo leer el archivo como DXF ({exc.__class__.__name__}). "
                             "Guárdalo como «DXF AutoCAD 2013» o posterior.")
        return SyncPayload(project_id=project_id, version=version, source="dxf", elements=[]), report
    if auditor.has_errors:
        report.warnings.append(f"el DXF tenía {len(auditor.errors)} error(es) internos que se "
                               "repararon al leerlo; revisa que el dibujo esté completo.")

    scale, units_txt = _UNITS.get(int(doc.header.get("$INSUNITS", 0)), (1.0, "desconocidas"))
    report.units = units_txt
    if scale != 1.0:
        report.warnings.append(f"el dibujo está en {units_txt}; se convirtió a metros. "
                               "La regla del equipo es dibujar en metros.")
    elif units_txt.startswith("sin"):
        report.warnings.append("el dibujo no declara unidades; se asume que 1 unidad = 1 m.")

    names = {layer.dxf.name for layer in doc.layers}
    for name in names:
        upper = name.upper().strip()
        if upper in LAYER_CATEGORY and name != upper:
            report.warnings.append(f"la capa «{name}» se tomó como {upper}; renómbrala exacto.")
    for std in LAYER_CATEGORY:
        if not any(n.upper().strip() == std for n in names):
            report.warnings.append(f"no hay capa {std} en el plano.")

    elements: list[Element] = []
    for entity in doc.modelspace():
        layer = entity.dxf.layer.upper().strip()
        if layer not in LAYER_CATEGORY:
            continue
        kind = entity.dxftype()
        handle = entity.dxf.handle
        where = f"capa {layer}, entidad {kind} #{handle}"
        if kind == "INSERT":
            report.errors.append(f"{where}: es un bloque. Explótalo (comando EXPLODE) para que "
                                 "se pueda medir.")
            continue
        if kind not in ("LWPOLYLINE", "POLYLINE"):
            if kind in ("LINE", "ARC"):
                report.errors.append(f"{where}: son líneas sueltas. Dibuja el contorno con una "
                                     "polilínea cerrada (PLINE + Cerrar).")
            elif kind not in ("TEXT", "MTEXT", "DIMENSION", "HATCH"):
                report.warnings.append(f"{where}: tipo de entidad que no se mide; se ignora.")
            continue
        pts, closed, bulges = _vertices(entity)
        if not closed:
            report.errors.append(f"{where}: la polilínea no está cerrada. Ciérrala (propiedad "
                                 "«Cerrada» = Sí).")
            continue
        if bulges:
            report.warnings.append(f"{where}: tiene tramos curvos; se midió como si fueran rectos.")
        pts = [(x * scale, y * scale) for x, y in _clean(pts)]
        if len(pts) < 3:
            report.errors.append(f"{where}: tiene menos de 3 vértices distintos.")
            continue
        element = _element(layer, handle, pts, level, elevation_m, height_m, slab_thickness_m,
                           report, where)
        if element:
            elements.append(element)
            report.layers[layer] = report.layers.get(layer, 0) + 1

    report.elements = len(elements)
    if not elements and not report.errors:
        report.errors.append("no se encontró ningún elemento medible en las capas MUROS, "
                             "COLUMNAS o LOSAS.")
    payload = SyncPayload(project_id=project_id, version=version, source="dxf",
                          elements=elements)
    return payload, report


def _element(layer: str, handle: str, pts: list[Pt], level: str, z: float, height: float,
             slab_t: float | None, report: DxfReport, where: str) -> Element | None:
    xs, ys = [p[0] for p in pts], [p[1] for p in pts]
    area = polygon_area(pts)
    perimeter = polygon_perimeter(pts)
    rect = rectangle_sides(pts)
    g = Geometry(bbox_min=(min(xs), min(ys), z), bbox_max=(max(xs), max(ys), z))
    params: dict[str, float | int | str | bool] = {
        "layer": layer, "handle": handle, "plan_area_m2": round(area, 4)}

    if layer == "MUROS":
        if rect is None:
            report.errors.append(f"{where}: el muro no es un rectángulo. Divídelo en tramos "
                                 "rectos, una polilínea por tramo.")
            return None
        length, thickness = rect
        face = length * height
        g = g.model_copy(update={
            "length_m": round(length, 4), "thickness_m": round(thickness, 4),
            "height_m": height, "area_m2": round(face, 4),
            "lateral_area_m2": round(2 * face, 4), "volume_m3": round(area * height, 4)})
    elif layer == "COLUMNAS":
        if rect is None:
            report.warnings.append(f"{where}: columna no rectangular; se midió por su contorno.")
        g = g.model_copy(update={
            "height_m": height, "width_m": round(rect[1], 4) if rect else None,
            "lateral_area_m2": round(perimeter * height, 4),
            "volume_m3": round(area * height, 4)})
    else:  # LOSAS
        g = g.model_copy(update={
            "area_m2": round(area, 4), "thickness_m": slab_t,
            "volume_m3": round(area * slab_t, 4) if slab_t else None})
    return Element(
        element_id=f"DXF-{handle}",
        source_type="cad_2d",
        category=LAYER_CATEGORY[layer],
        family_name=layer,
        level=level,
        geometry=g,
        parameters=params,
    )


def main(argv: list[str] | None = None) -> int:
    import argparse

    p = argparse.ArgumentParser(description="Revisa un plano DXF con las reglas del equipo.")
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
    sys.exit(main())
