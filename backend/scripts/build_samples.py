"""Genera el caso de prueba SINTÉTICO para desarrollo y ensayo de la demo.

    uv run python scripts/build_samples.py

Crea en ``samples/``:
* ``v1.json`` / ``v2.json``: edificio de 2 niveles (10 × 8 m) como lo enviaría el plugin Revit.
* ``cad_v1.json``: plano 2D (capas MUROS/COLUMNAS) con un desfase controlado.
* ``presupuesto_preliminar.xlsx``: Excel del proyectista con texto libre y errores sembrados.
* ``control_sintetico.xlsx``: presupuesto de control generado desde el modelo (solo para
  probar la tabla de contraste; el real lo prepara Civil en S10/Excel).

Errores sembrados en v1 (los que la auditoría debe encontrar):
1. Columna duplicada en el mismo volumen (#3008 y #3108).
2. Familia mal nombrada en categoría genérica (#5001 "Col_C2_30x50") → la IA la clasifica.
3. Excel sin encofrado de columnas ni tarrajeo de muros (partidas fantasma).
4. Excel con concreto de vigas cobrado dos veces.
5. Excel con metrado de muros de ladrillo desfasado.
6. Excel con líneas ambiguas / fuera de catálogo (van a revisión).
7. Plano 2D con el muro #8492 más corto (6.00 m vs. 6.20 m) y un muro que no está en 3D.

Cambio v1 → v2: el muro #8492 se extiende de 6.20 m a 8.00 m y se agrega la columna #3201.
"""

from __future__ import annotations

import copy
import csv
import json
from decimal import Decimal
from pathlib import Path

import ezdxf
from openpyxl import Workbook

from kipubim.domain.classifier import PartidaClassifier
from kipubim.domain.engine import CostEngine
from kipubim.domain.models import SyncPayload
from kipubim.infrastructure.catalog_file import load_catalog
from kipubim.infrastructure.datos import formato as F
from kipubim.infrastructure.datos.exportar import filas_catalogo
from kipubim.infrastructure.datos.plantilla import escribir_filas, libro_vacio
from kipubim.infrastructure.labeled_file import DEFAULT_LABELED

OUT = Path(__file__).resolve().parents[1] / "samples"
PROJECT = "edificio-arequipa-01"
LEVELS = [("Nivel 1", 0.0), ("Nivel 2", 3.0)]
STOREY = 3.0


def box(eid, category, family, level, material, x0, y0, z0, x1, y1, z1, **extra):
    lx, ly, lz = x1 - x0, y1 - y0, z1 - z0
    return {
        "element_id": str(eid),
        "source_type": "bim_3d",
        "category": category,
        "family_name": family,
        "level": level,
        "material": material,
        "geometry": {
            "bbox_min": [x0, y0, z0],
            "bbox_max": [x1, y1, z1],
            "volume_m3": round(lx * ly * lz, 4),
            **extra,
        },
        "parameters": {"rebar_modeled": False},
    }


def column(eid, level, z, x, y, b=0.4, h=0.4, family="C1_40x40", category="Structural Columns"):
    e = box(eid, category, family, level, "Concreto f'c=210", x, y, z, x + b, y + h, z + STOREY)
    e["geometry"] |= {"height_m": STOREY, "lateral_area_m2": round(2 * (b + h) * STOREY, 4)}
    return e


def beam(eid, level, z, x0, y0, x1, y1, b=0.25, d=0.5):
    length = abs(x1 - x0) + abs(y1 - y0)
    zt = z + STOREY
    if x1 != x0:
        e = box(eid, "Structural Framing", "V-101_25x50", level, "Concreto f'c=210", x0, y0, zt - d, x1, y0 + b, zt)
    else:
        e = box(eid, "Structural Framing", "V-102_25x50", level, "Concreto f'c=210", x0, y0, zt - d, x0 + b, y1, zt)
    e["geometry"] |= {
        "length_m": length,
        "volume_m3": round(b * d * length, 4),
        "lateral_area_m2": round((2 * d + b) * length, 4),
    }
    return e


def wall(eid, level, z, x0, y0, length, along_x=True, t=0.15, h=2.5,
         family="Muro_Gen_15cm_Final_v2", material="Ladrillo King Kong 18 huecos"):
    x1, y1 = (x0 + length, y0 + t) if along_x else (x0 + t, y0 + length)
    e = box(eid, "Walls", family, level, material, x0, y0, z, x1, y1, z + h)
    area = round(length * h, 4)
    e["geometry"] |= {
        "length_m": length, "height_m": h, "thickness_m": t, "area_m2": area,
        "lateral_area_m2": round(2 * area, 4), "volume_m3": round(area * t, 4),
    }
    return e


def slab(eid, level, z):
    e = box(eid, "Floors", "Losa_Aligerada_20", level, "Losa aligerada h=20", 0, 0, z + STOREY - 0.2, 10, 8, z + STOREY)
    e["geometry"] |= {"area_m2": 80.0, "thickness_m": 0.2, "volume_m3": 16.0}
    return e


def footing(eid, x, y):
    e = box(eid, "Structural Foundations", "Z-1_150x150", "Cimentación", "Concreto f'c=210",
            x - 0.55, y - 0.55, -1.2, x + 0.95, y + 0.95, -0.6)
    return e


def build_v1() -> dict:
    els = []
    corners = [(0, 0), (9.6, 0), (0, 7.6), (9.6, 7.6)]
    for i, (x, y) in enumerate(corners):
        els.append(footing(1001 + i, x, y))
    for li, (level, z) in enumerate(LEVELS):
        for i, (x, y) in enumerate(corners):
            els.append(column(3001 + li * 100 + i, level, z, x, y))
        els += [
            beam(4001 + li * 100, level, z, 0, 0, 10, 0),
            beam(4002 + li * 100, level, z, 0, 7.75, 10, 7.75),
            beam(4003 + li * 100, level, z, 0, 0, 0, 8),
            beam(4004 + li * 100, level, z, 9.75, 0, 9.75, 8),
        ]
        els.append(slab(6001 + li, level, z))
        els += [
            wall(8001 + li * 100, level, z, 0.4, 0.0, 9.2),
            wall(8002 + li * 100, level, z, 0.0, 0.4, 7.2, along_x=False),
            wall(8003 + li * 100, level, z, 9.6, 0.4, 7.2, along_x=False),
            wall(7001 + li, level, z, 0.4, 7.6, 3.0, t=0.20, family="Placa_PL1",
                 material="Concreto armado f'c=210"),
        ]
    # Muro interior del Nivel 2 que se modifica en v2 (ElementId del contrato de datos).
    els.append(wall(8492, "Nivel 2", 3.0, 3.4, 4.0, 6.2))
    # Error sembrado 1: columna duplicada sobre #3008 (mismo volumen, Nivel 2).
    dup = column(3108, "Nivel 2", 3.0, 9.6, 7.6)
    els.append(dup)
    # Error sembrado 2: columna modelada como "modelo genérico" con nombre de familia libre.
    els.append(column(5001, "Nivel 1", 0.0, 4.8, 3.8, b=0.3, h=0.5,
                      family="Col_C2_30x50", category="Generic Models"))
    return {"project_id": PROJECT, "version": "v1", "source": "revit_plugin",
            "timestamp": "2026-11-28T10:30:00-05:00", "elements": els}


def build_v2(v1: dict) -> dict:
    v2 = copy.deepcopy(v1)
    v2["version"] = "v2"
    v2["timestamp"] = "2026-11-28T10:45:00-05:00"
    for i, e in enumerate(v2["elements"]):
        if e["element_id"] == "8492":
            v2["elements"][i] = wall(8492, "Nivel 2", 3.0, 1.6, 4.0, 8.0)
    v2["elements"].append(column(3201, "Nivel 2", 3.0, 4.8, 3.8))
    return v2


def build_cad(v1: dict) -> dict:
    """Plano 2D: muros y columnas del Nivel 2 en planta (como lo entregaría el parser DXF)."""
    els = []
    for e in v1["elements"]:
        if e["level"] != "Nivel 2" or e["category"] not in ("Walls", "Structural Columns"):
            continue
        if e["element_id"] == "3108":
            continue  # el duplicado no existe en el plano
        g = e["geometry"]
        layer = "MUROS" if e["category"] == "Walls" else "COLUMNAS"
        cad = {
            "element_id": f"DXF-{e['element_id']}",
            "source_type": "cad_2d",
            "category": e["category"],
            "family_name": layer,
            "level": "Nivel 2",
            "geometry": {
                "bbox_min": g["bbox_min"][:2] + [3.0],
                "bbox_max": g["bbox_max"][:2] + [3.0],
                "length_m": g.get("length_m"),
                "height_m": 2.5 if layer == "MUROS" else None,
            },
            "parameters": {"layer": layer},
        }
        if e["element_id"] == "8492":  # desfase sembrado: el plano dice 6.00 m
            cad["geometry"]["length_m"] = 6.0
            cad["geometry"]["bbox_max"][0] = cad["geometry"]["bbox_min"][0] + 6.0
        els.append(cad)
    # Muro dibujado en el plano que no existe en el modelo 3D.
    els.append({
        "element_id": "DXF-EXTRA-01", "source_type": "cad_2d", "category": "Walls",
        "family_name": "MUROS", "level": "Nivel 2",
        "geometry": {"bbox_min": [6.0, 1.0, 3.0], "bbox_max": [6.15, 3.5, 3.0], "length_m": 2.5},
        "parameters": {"layer": "MUROS"},
    })
    return {"project_id": PROJECT, "version": "v1", "source": "dxf_web", "elements": els}


def _rect(msp, layer: str, x0: float, y0: float, x1: float, y1: float) -> None:
    msp.add_lwpolyline([(x0, y0), (x1, y0), (x1, y1), (x0, y1)], close=True,
                       dxfattribs={"layer": layer})


def write_dxf(path: Path, v1: dict) -> None:
    """Plano real (DXF) del Nivel 2, coherente con v1 y con los mismos errores que cad_v1."""
    doc = ezdxf.new("R2013", setup=True)
    doc.header["$INSUNITS"] = 6  # metros
    for name, color in (("MUROS", 1), ("COLUMNAS", 5), ("LOSAS", 8), ("COTAS", 2)):
        doc.layers.add(name, color=color)
    msp = doc.modelspace()
    for e in v1["elements"]:
        if e["level"] != "Nivel 2" or e["element_id"] == "3108":
            continue
        (x0, y0, _), (x1, y1, _) = e["geometry"]["bbox_min"], e["geometry"]["bbox_max"]
        if e["category"] == "Walls":
            if e["element_id"] == "8492":  # desfase sembrado: 6.00 m en el plano
                x1 = x0 + 6.0
            _rect(msp, "MUROS", x0, y0, x1, y1)
        elif e["category"] == "Structural Columns":
            _rect(msp, "COLUMNAS", x0, y0, x1, y1)
        elif e["category"] == "Floors":
            _rect(msp, "LOSAS", x0, y0, x1, y1)
    _rect(msp, "MUROS", 6.0, 1.0, 6.15, 3.5)  # muro que no existe en el modelo 3D
    msp.add_text("PLANTA NIVEL 2 — caso de prueba sintético", height=0.25,
                 dxfattribs={"layer": "COTAS"}).set_placement((0, -1))
    doc.saveas(path)


def write_dxf_with_errors(path: Path) -> None:
    """Plano «mal dibujado» para practicar el revisor (kipubim-dxf / KIPUREVISAR)."""
    doc = ezdxf.new("R2013", setup=True)
    doc.header["$INSUNITS"] = 4  # milímetros (se convierte, con aviso)
    doc.layers.add("Muros")      # nombre no exacto (aviso)
    doc.layers.add("COLUMNAS")
    msp = doc.modelspace()
    msp.add_lwpolyline([(0, 0), (5000, 0), (5000, 150)], close=False,
                       dxfattribs={"layer": "Muros"})                     # abierta
    msp.add_line((0, 1000), (4000, 1000), dxfattribs={"layer": "Muros"})  # línea suelta
    msp.add_lwpolyline([(0, 2000), (3000, 2000), (3000, 3500), (1500, 3500), (1500, 2150),
                        (0, 2150)], close=True, dxfattribs={"layer": "Muros"})  # muro en L
    block = doc.blocks.new("COL40")
    block.add_lwpolyline([(0, 0), (400, 0), (400, 400), (0, 400)], close=True)
    msp.add_blockref("COL40", (6000, 0), dxfattribs={"layer": "COLUMNAS"})  # bloque
    _rect(msp, "COLUMNAS", 8000, 0, 8400, 400)                               # correcta
    doc.saveas(path)


def write_team_workbook(path: Path, catalog, control: list[tuple], preliminary: list[tuple]) -> None:
    """Libro del equipo lleno con datos de EJEMPLO (lo que el equipo hará en Google Sheets)."""
    wb = libro_vacio()
    rows = filas_catalogo(list(catalog.apus.values()))
    # Partida extra para poder simular una alternativa constructiva (muro de bloque).
    rows[F.APUS].append({
        "codigo": "OE.3.1.2", "nombre": "Muro de bloque de concreto 15x20x40 (alternativa)",
        "unidad": "m2", "mano_obra": 24.0, "materiales": 38.5, "equipos": 1.2, "merma": 4,
        "hh": 0.9, "fuente": "EJEMPLO — reemplazar por APU real (Civil)", "fecha": "nov-2026",
        "alias": "muro de bloquetas; bloque de concreto"})
    for hoja, filas in rows.items():
        escribir_filas(wb, hoja, filas)
    with open(DEFAULT_LABELED, encoding="utf-8", newline="") as fh:
        escribir_filas(wb, F.DESCRIPCIONES, [
            {"descripcion": r["description"], "unidad": r["unit"] or None, "codigo": r["code"]}
            for r in csv.DictReader(fh)])
    escribir_filas(wb, F.ERRORES, [
        {"id": "ERR-01", "version": "v1", "tipo": "Duplicidad", "donde": "Modelo Revit",
         "element_id": 3108, "descripcion": "Columna duplicada sobre la #3008 (Nivel 2)",
         "esperado": "Alerta de elemento duplicado en el mismo volumen"},
        {"id": "ERR-02", "version": "v1", "tipo": "Familia o capa mal nombrada",
         "donde": "Modelo Revit", "element_id": 5001, "partida": "OE.2.3.7.1",
         "descripcion": "Columna modelada como Modelo genérico «Col_C2_30x50»",
         "esperado": "La IA la clasifica como concreto en columnas, con su % de confianza"},
        {"id": "ERR-03", "version": "v1", "tipo": "Partida fantasma",
         "donde": "Presupuesto Excel", "partida": "OE.3.2.1",
         "descripcion": "El Excel preliminar no incluye el tarrajeo de muros",
         "esperado": "Alerta de partida fantasma: tarrajeo en ambas caras de los muros"},
        {"id": "ERR-04", "version": "v1", "tipo": "Partida fantasma",
         "donde": "Presupuesto Excel", "partida": "OE.2.3.7.2",
         "descripcion": "El Excel preliminar no incluye el encofrado de columnas",
         "esperado": "Alerta de partida fantasma (encofrado de columnas)"},
        {"id": "ERR-05", "version": "v1", "tipo": "Duplicidad", "donde": "Presupuesto Excel",
         "partida": "OE.2.3.8.1", "descripcion": "Concreto de vigas cobrado dos veces",
         "esperado": "Alerta de partida cobrada dos veces"},
        {"id": "ERR-06", "version": "v1", "tipo": "Desfase 2D/3D", "donde": "Plano DXF",
         "element_id": 8492, "capa": "MUROS",
         "descripcion": "En el plano el muro #8492 mide 6.00 m; en el modelo 6.20 m",
         "esperado": "Desfase 2D/3D de largo en el muro #8492"},
        {"id": "ERR-07", "version": "v1", "tipo": "Desfase 2D/3D", "donde": "Plano DXF",
         "capa": "MUROS", "descripcion": "Muro dibujado en el plano que no está en el modelo",
         "esperado": "Elemento del plano sin equivalente en el modelo 3D"},
    ])
    escribir_filas(wb, F.ESCENARIOS, [
        {"id": "ESC-01", "nombre": "Alza general de materiales", "tipo": "Variación de precio",
         "partida": "TODAS", "componente": "Materiales", "variacion": 8,
         "supuesto": "EJEMPLO — inflación de insumos de construcción en el periodo de obra",
         "fuente": "EJEMPLO — reemplazar por índice INEI / boletín"},
        {"id": "ESC-02", "nombre": "Alza del acero en columnas", "tipo": "Variación de precio",
         "partida": "OE.2.3.7.3", "componente": "Materiales", "variacion": 15,
         "supuesto": "EJEMPLO — alza del acero corrugado",
         "fuente": "EJEMPLO — reemplazar por cotización"},
        {"id": "ESC-03", "nombre": "Muro de bloque en lugar de ladrillo",
         "tipo": "Alternativa constructiva", "partida": "OE.3.1.1", "alternativa": "OE.3.1.2",
         "supuesto": "EJEMPLO — mismo metrado de muro, otro sistema constructivo",
         "fuente": "EJEMPLO — APU de la alternativa (Civil)"},
    ])
    escribir_filas(wb, F.KPIS, [
        {"kpi": "Tiempo de auditoría", "que_mide": "Horas para revisar el presupuesto",
         "calculo": "Horas de revisión manual menos horas con KipuBIM", "unidad": "horas",
         "fuente": "EJEMPLO — medición del equipo"},
        {"kpi": "Impacto detectado", "que_mide": "Soles en omisiones y duplicidades",
         "calculo": "Suma del impacto de las alertas de la auditoría", "unidad": "S/",
         "fuente": "Motor determinista"},
    ])
    escribir_filas(wb, F.NO_BIM, [
        {"supuesto": "Recargo por corregir un error de metrado como adenda en obra",
         "valor": 1.5, "unidad": "veces el costo original",
         "fuente": "EJEMPLO — reemplazar por un dato con fuente"}])
    escribir_filas(wb, F.CONTROL, [
        {"codigo": code, "descripcion": name, "unidad": unit, "metrado": float(q),
         "precio": float(pu)}
        for _, name, unit, q, pu, code in control])
    escribir_filas(wb, F.PRELIMINAR, [
        {"item": r[0], "descripcion": r[1], "unidad": r[2], "metrado": float(r[3]),
         "precio": float(r[4])}
        for r in preliminary if len(r) == 5])
    wb.save(path)


def write_xlsx(path: Path, title: str, rows: list[tuple]) -> None:
    wb = Workbook()
    ws = wb.active
    ws.title = "Presupuesto"
    ws.append([title])
    ws.append(["Proyecto: Edificio multifamiliar Arequipa (caso de prueba sintético)"])
    ws.append([])
    ws.append(["Ítem", "Descripción", "Und.", "Metrado", "Precio Unitario", "Parcial"])
    for row in rows:
        if len(row) == 2:  # título de capítulo
            ws.append([row[0], row[1]])
            continue
        item, desc, unit, qty, pu = row
        ws.append([item, desc, unit, float(qty), float(pu), round(float(qty) * float(pu), 2)])
    wb.save(path)


def main() -> None:
    OUT.mkdir(exist_ok=True)
    v1 = build_v1()
    v2 = build_v2(v1)
    cad = build_cad(v1)
    for name, data in [("v1.json", v1), ("v2.json", v2), ("cad_v1.json", cad)]:
        (OUT / name).write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")

    catalog = load_catalog()
    engine = CostEngine(catalog, PartidaClassifier(catalog))
    budget = engine.build_budget(SyncPayload.model_validate(v1))
    q = budget.quantity_by_code()
    price = {c: a.unit_price_pen for c, a in catalog.apus.items()}

    def r(code: str, factor: str = "1") -> Decimal:
        return (q[code] * Decimal(factor)).quantize(Decimal("0.01"))

    # Presupuesto preliminar del proyectista: texto libre, abreviaturas y errores sembrados.
    preliminary = [
        ("01", "OBRAS PROVISIONALES"),
        ("01.01", "Obras provisionales y trabajos preliminares", "glb", 1, 3500),
        ("02", "ESTRUCTURAS"),
        ("02.01", "Excav. manual de zanjas p/zapatas", "m3", r("OE.2.1.1"), price["OE.2.1.1"]),
        ("02.02", "Elim. material excedente D=5km", "m3", r("OE.2.1.2"), price["OE.2.1.2"]),
        ("02.03", "C°A° zapatas f'c=210", "m3", r("OE.2.3.1.1"), price["OE.2.3.1.1"]),
        ("02.04", "Acero corrugado zapatas fy=4200", "kg", r("OE.2.3.1.3"), price["OE.2.3.1.3"]),
        ("02.05", "Conc. col. f'c 210", "m3", r("OE.2.3.7.1"), price["OE.2.3.7.1"]),
        # Omitido a propósito: encofrado de columnas (partida fantasma).
        ("02.06", "Acero fy=4200 en columnas", "kg", r("OE.2.3.7.3"), price["OE.2.3.7.3"]),
        ("02.07", "VIGAS: CONCRETO FC 210", "m3", r("OE.2.3.8.1"), price["OE.2.3.8.1"]),
        ("02.08", "Concreto en vigas f'c=210 (2do nivel)", "m3", r("OE.2.3.8.1"), price["OE.2.3.8.1"]),
        ("02.09", "Encof y desencof", "m2", r("OE.2.3.8.2"), price["OE.2.3.8.2"]),
        ("02.10", "VIGAS ACERO FY 4200", "kg", r("OE.2.3.8.3"), price["OE.2.3.8.3"]),
        ("02.11", "Losa aligerada: concreto f'c 210 (h=20cm)", "m3", r("OE.2.3.9.1"), price["OE.2.3.9.1"]),
        ("02.12", "Encofrado techo aligerado", "m2", r("OE.2.3.9.2"), price["OE.2.3.9.2"]),
        ("02.13", "Acero en losa aligerada", "kg", r("OE.2.3.9.3"), price["OE.2.3.9.3"]),
        ("02.14", "Ladrillo hueco 30x30x15 para techo", "und", r("OE.2.3.9.4"), price["OE.2.3.9.4"]),
        ("02.15", "Placas: concreto f'c=210", "m3", r("OE.2.3.10.1"), price["OE.2.3.10.1"]),
        ("02.16", "Encofrado de placas", "m2", r("OE.2.3.10.2"), price["OE.2.3.10.2"]),
        ("02.17", "Placas: acero corrugado fy 4200", "kg", r("OE.2.3.10.3"), price["OE.2.3.10.3"]),
        ("03", "ARQUITECTURA"),
        ("03.01", "Muro de ladrillo K.K. 18 huecos aparejo soga", "m2", r("OE.3.1.1", "0.85"), price["OE.3.1.1"]),
        # Omitido a propósito: tarrajeo de muros (partida fantasma).
        ("03.02", "Tarrajeo en columnas", "m2", r("OE.3.2.2"), price["OE.3.2.2"]),
        ("03.03", "Cielo raso con mezcla 1:5", "m2", r("OE.3.3.1"), price["OE.3.3.1"]),
        ("03.04", "Pintura látex 2 manos en muros interiores", "m2", r("OE.3.4.1"), price["OE.3.4.1"]),
    ]
    write_xlsx(OUT / "presupuesto_preliminar.xlsx", "PRESUPUESTO PRELIMINAR (SINTÉTICO)", preliminary)

    # Control sintético: los mismos metrados del modelo con nombres oficiales (±0.5 % de redondeo).
    control = [
        (f"C.{i:02d}", catalog.apus[code].name, catalog.apus[code].unit, r(code, "1.004"), price[code])
        for i, code in enumerate(sorted(q), start=1)
    ]
    write_xlsx(OUT / "control_sintetico.xlsx", "PRESUPUESTO DE CONTROL (SINTÉTICO, NO S10 REAL)", control)

    write_dxf(OUT / "plano_nivel2.dxf", v1)
    write_dxf_with_errors(OUT / "plano_con_errores.dxf")
    write_team_workbook(OUT / "kipubim_datos_ejemplo.xlsx", catalog,
                        [(*c, code) for c, code in zip(control, sorted(q), strict=True)],
                        preliminary)
    print(f"Muestras escritas en {OUT}")
    print(f"Total v1 calculado: S/ {budget.total_cost_pen:,}")


if __name__ == "__main__":
    main()
