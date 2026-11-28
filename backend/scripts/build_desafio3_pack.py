"""Genera el paquete oficial de datos del Hackathon Desafío 3 (UNSA 2026) en ``datos/desafio3/``.

Uso (desde backend/):
    uv run python scripts/build_desafio3_pack.py

Fuentes oficiales consumidas (solo lectura, en ``utils/resources/``):
* ``09_Datos_del_Proyecto.json`` (geometría, catálogo 34 partidas, V01/V02, APUs, auditoría)
* ``06_APU.xlsx`` (desglose oficial ARQ-001, ARQ-006, ARQ-007)
* ``07_Presupuesto_con_Errores.xlsx`` (registros de auditoría con errores sembrados)
* ``01_Datos_del_Desafio_3.pdf`` (reglas de metrado, cuantías de acero, GG/Utilidad/IGV)

Salidas en ``datos/desafio3/``:
1. ``v1_desafio3.json`` y ``v2_desafio3.json`` — ``SyncPayload`` completos (520 elementos c/u, 4 pisos).
2. ``plano_desafio3_n1.dxf`` y ``plano_desafio3_n2.dxf`` — DXF R2010 en metros, validados con ``read_dxf``.
3. ``cronograma_desafio3.xlsx`` — cronograma maestro F1..F4.
4. ``presupuesto_errores_desafio3.xlsx`` — copia fiel de ``07_Presupuesto_con_Errores.xlsx``.
5. ``presupuesto_control_desafio3.xlsx`` — presupuesto de control V01 calculado independientemente.
6. ``apus_desafio3.json`` — catálogo KipuBIM (34 partidas EST/ARQ/SAN/ELE, reglas y fantasmas).
7. ``kipubim_datos_desafio3.xlsx`` — libro unificado del equipo compatible con ``formato.py`` y ``validar.py``.
"""

from __future__ import annotations

import json
import shutil
from collections import defaultdict
from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path

import ezdxf
from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side

from kipubim.domain.audit import Auditor
from kipubim.domain.catalog import build_catalog
from kipubim.domain.classifier import PartidaClassifier
from kipubim.domain.diff import budget_diff, contrast_table
from kipubim.domain.engine import CostEngine
from kipubim.domain.models import APU, AppliesTo, APUComponents, GhostDependency, SyncPayload
from kipubim.domain.preliminary import classify_rows
from kipubim.infrastructure.catalog_file import load_catalog
from kipubim.infrastructure.datos import formato as F
from kipubim.infrastructure.datos.convertir import convertir
from kipubim.infrastructure.datos.exportar import filas_catalogo
from kipubim.infrastructure.datos.plantilla import escribir_filas, libro_vacio
from kipubim.infrastructure.datos.validar import validar
from kipubim.infrastructure.dxf import read_dxf
from kipubim.infrastructure.excel import read_budget_rows

REPO_ROOT = Path(__file__).resolve().parents[2]
RESOURCES = REPO_ROOT / "utils" / "resources"
OUT = REPO_ROOT / "datos" / "desafio3"

PROJECT_ID = "multifamiliar-unsa-d3"
SOURCE_TAG = "desafio3_oficial"

# --------------------------------------------------------------------------- #
# Utilidades
# --------------------------------------------------------------------------- #

UNIT_MAP = {
    "m³": "m3",
    "m²": "m2",
    "m": "m",
    "kg": "kg",
    "und.": "und",
    "und": "und",
    "pto.": "pto",
    "pto": "pto",
}


def norm_unit(u: str) -> str:
    return UNIT_MAP.get(u.strip(), u.strip())


def clean_str(s: str | None) -> str | None:
    if s is None:
        return None
    return s.replace("\u2019", "'").replace("\u2018", "'").strip()


def r6(v: float) -> float:
    return round(float(v), 6)


def r4(v: float) -> float:
    return round(float(v), 4)


def money(v: Decimal) -> Decimal:
    return v.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


# --------------------------------------------------------------------------- #
# 1. Catálogo de 34 APUs oficiales (apus_desafio3.json)
# --------------------------------------------------------------------------- #

# Desglose (mano_obra, materiales, equipos, merma_pct, hh, norma, aliases) por código.
# ARQ-001, ARQ-006 y ARQ-007 provienen exactamente de 06_APU.xlsx.
# Las demás partidas conservan el P.U. oficial exacto de 05_Catalogo_de_Partidas.xlsx.
APU_META: dict[str, dict] = {
    "EST-001": {
        "mo": 42.00, "mat": 0.00, "eq": 13.00, "merma": 0.0, "hh": 1.80,
        "norma": "PDF D3 pp. 5-6 — Estructuras: Movimiento de tierras",
        "aliases": ["excavacion manual", "excav. manual", "excavacion zanjas"],
    },
    "EST-002": {
        "mo": 92.00, "mat": 298.00, "eq": 30.00, "merma": 5.0, "hh": 3.40,
        "norma": "PDF D3 pp. 5-6 — Estructuras: Concreto en cimentaciones",
        "aliases": ["concreto cimentaciones", "c°a° cimentaciones", "concreto zapatas"],
    },
    "EST-003": {
        "mo": 115.00, "mat": 355.00, "eq": 40.00, "merma": 5.0, "hh": 4.20,
        "norma": "PDF D3 pp. 4-6 — Concreto columnas f'c=28 MPa (sección × altura libre)",
        "aliases": ["concreto columnas", "conc. columnas fc 28", "columna c-01 concreto", "c°a° columnas"],
        "quantity_formula": "volume_m3",
        "applies_to": AppliesTo(
            categories=["Structural Columns", "OST_StructuralColumns"],
            material_keywords=["concreto"],
        ),
        "ghosts": [
            ("EST-007", "lateral_area_m2", None,
             "PDF D3 p. 5: perímetro × altura libre (sin deducir encuentros; simplificación académica)."),
            ("EST-006", "volume_m3 * 120", "if_rebar_not_modeled",
             "PDF D3 p. 5: cuantía estimada opcional de 120 kg/m³ para columnas."),
        ],
    },
    "EST-004": {
        "mo": 110.00, "mat": 342.00, "eq": 38.00, "merma": 5.0, "hh": 4.00,
        "norma": "PDF D3 pp. 4-6 — Concreto vigas f'c=28 MPa (luz libre × ancho × (peralte − e_losa))",
        "aliases": ["concreto vigas", "conc. vigas fc 28", "viga v-01 concreto", "c°a° vigas"],
        "quantity_formula": "volume_m3",
        "applies_to": AppliesTo(
            categories=["Structural Framing", "OST_StructuralFraming"],
            material_keywords=["concreto"],
        ),
        "ghosts": [
            ("EST-008", "lateral_area_m2", None,
             "PDF D3 p. 5: luz libre × [ancho + 2 × (peralte − espesor losa)]."),
            ("EST-006", "volume_m3 * 140", "if_rebar_not_modeled",
             "PDF D3 p. 5: cuantía estimada opcional de 140 kg/m³ para vigas."),
        ],
    },
    "EST-005": {
        "mo": 102.00, "mat": 333.00, "eq": 35.00, "merma": 5.0, "hh": 3.80,
        "norma": "PDF D3 pp. 4-6 — Concreto losas f'c=28 MPa ((área bruta − huecos) × espesor)",
        "aliases": ["concreto losas", "conc. losa maciza", "losa l-01 concreto", "c°a° losas"],
        "quantity_formula": "volume_m3",
        "applies_to": AppliesTo(
            categories=["Floors", "OST_Floors"],
            material_keywords=["concreto"],
        ),
        "ghosts": [
            ("EST-009", "lateral_area_m2", None,
             "PDF D3 p. 5: área neta de losa menos proyección de vigas libres y columnas."),
            ("EST-006", "volume_m3 * 90", "if_rebar_not_modeled",
             "PDF D3 p. 5: cuantía estimada opcional de 90 kg/m³ para losas."),
        ],
    },
    "EST-006": {
        "mo": 1.50, "mat": 4.80, "eq": 0.20, "merma": 3.0, "hh": 0.06,
        "norma": "PDF D3 pp. 5-6 — Acero de refuerzo (cuantías 120/140/90 kg/m³; V02 S/ 7.20/kg)",
        "aliases": ["acero corrugado", "fierro de refuerzo", "acero estructural fy 4200"],
    },
    "EST-007": {
        "mo": 46.00, "mat": 35.00, "eq": 4.00, "merma": 0.0, "hh": 1.60,
        "norma": "PDF D3 pp. 5-6 — Encofrado de columnas (perímetro × altura libre)",
        "aliases": ["encof. columnas", "encofrado y desencofrado columnas"],
    },
    "EST-008": {
        "mo": 43.00, "mat": 33.00, "eq": 4.00, "merma": 0.0, "hh": 1.50,
        "norma": "PDF D3 pp. 5-6 — Encofrado de vigas (fondo y caras libres bajo losa)",
        "aliases": ["encof. vigas", "encofrado y desencofrado vigas"],
    },
    "EST-009": {
        "mo": 35.00, "mat": 27.00, "eq": 3.00, "merma": 0.0, "hh": 1.20,
        "norma": "PDF D3 pp. 5-6 — Encofrado de losas (área neta descontando vigas y columnas)",
        "aliases": ["encof. losas", "encofrado de techo", "encofrado y desencofrado losas"],
    },
    # Exacto de 06_APU.xlsx (PDF p. 9): Operario 0.8*25=20 + Peón 0.8*20=16 => MO 36;
    # Ladrillo 40*1.10=44 + Mortero 0.03*400=12 => Mat 56; Herramientas 8.3333%*36 => Eq 3; Total 95.
    "ARQ-001": {
        "mo": 36.00, "mat": 56.00, "eq": 3.00, "merma": 5.0, "hh": 1.60,
        "source": "06_APU.xlsx / PDF D3 p. 9 (nov-2026)",
        "norma": "PDF D3 pp. 6, 8-9 — Muro de ladrillo 15 cm (área bruta menos vanos por id_anfitrion)",
        "aliases": ["muro ladrillo 15cm", "muro exterior ladrillo", "albanileria ladrillo 15 cm", "tabique ladrillo"],
        "quantity_formula": "area_m2",
        "applies_to": AppliesTo(
            categories=["Walls", "OST_Walls"],
            material_keywords=["ladrillo"],
        ),
        "ghosts": [
            ("ARQ-002", "area_m2", None,
             "PDF D3 p. 8: tarrajeo interior sobre área neta del muro (una cara interior en M01/M02)."),
            ("ARQ-003", "area_m2", None,
             "PDF D3 p. 8: tarrajeo exterior sobre área neta del muro (una cara exterior en M01/M02)."),
            ("ARQ-004", "area_m2", None,
             "PDF D3 p. 8: pintura interior sobre área neta del muro (una cara interior en M01/M02)."),
            ("ARQ-005", "area_m2", None,
             "PDF D3 p. 8: pintura exterior sobre área neta del muro (una cara exterior en M01/M02)."),
        ],
    },
    "ARQ-002": {
        "mo": 23.00, "mat": 13.50, "eq": 1.50, "merma": 5.0, "hh": 0.90,
        "norma": "PDF D3 pp. 6, 8 — Tarrajeo interior (área neta cara interior)",
        "aliases": ["tarrajeo muros interior", "revoque interior", "tarr. int."],
    },
    "ARQ-003": {
        "mo": 27.50, "mat": 15.00, "eq": 2.50, "merma": 5.0, "hh": 1.10,
        "norma": "PDF D3 pp. 6, 8 — Tarrajeo exterior (área neta cara exterior)",
        "aliases": ["tarrajeo fachada", "tarrajeo muros exterior", "tarr. ext."],
    },
    "ARQ-004": {
        "mo": 9.50, "mat": 7.80, "eq": 0.70, "merma": 3.0, "hh": 0.35,
        "norma": "PDF D3 pp. 6, 8 — Pintura interior (área neta cara interior)",
        "aliases": ["pintura latex interior", "pint. interior muros"],
    },
    "ARQ-005": {
        "mo": 12.50, "mat": 10.50, "eq": 1.00, "merma": 3.0, "hh": 0.45,
        "norma": "PDF D3 pp. 6, 8 — Pintura exterior (área neta cara exterior)",
        "aliases": ["pintura fachada", "pintura latex exterior", "pint. exterior muros"],
    },
    # Exacto de 06_APU.xlsx: Operario 0.5*25=12.5 + Peón 0.4*20=8 => MO 20.50;
    # Cerámico 1.05*50=52.5 + Adhesivo 4*2.5=10 + Fragua 0.5*4=2 => Mat 64.50; Eq 0; Total 85.
    "ARQ-006": {
        "mo": 20.50, "mat": 64.50, "eq": 0.00, "merma": 5.0, "hh": 0.90,
        "source": "06_APU.xlsx / PDF D3 p. 6 (nov-2026)",
        "norma": "PDF D3 pp. 6, 8 — Piso cerámico (área neta declarada)",
        "aliases": ["piso ceramico", "ceramico piso", "piso sala comedor ceramico", "piso dormitorio ceramico"],
        "quantity_formula": "area_m2",
        "applies_to": AppliesTo(
            categories=["Floors", "OST_Floors"],
            material_keywords=["cerámic", "ceramic"],
        ),
    },
    # Exacto de 06_APU.xlsx: Operario 0.6*25=15 + Peón 0.5*20=10 => MO 25.00;
    # Porcelanato 1.05*80=84 + Adhesivo 5*2.8=14 + Fragua 0.5*4=2 => Mat 100.00; Eq 0; Total 125.
    "ARQ-007": {
        "mo": 25.00, "mat": 100.00, "eq": 0.00, "merma": 5.0, "hh": 1.10,
        "source": "06_APU.xlsx / PDF D3 pp. 6, 10 (nov-2026)",
        "norma": "PDF D3 pp. 6, 10 — Piso porcelanato (área neta declarada; cambio V02 en P01)",
        "aliases": ["piso porcelanato", "porcelanato sala comedor", "revestimiento porcelanato"],
        "quantity_formula": "area_m2",
        "applies_to": AppliesTo(
            categories=["Floors", "OST_Floors"],
            material_keywords=["porcelanat"],
        ),
    },
    "ARQ-008": {
        "mo": 9.00, "mat": 12.50, "eq": 0.50, "merma": 5.0, "hh": 0.35,
        "norma": "PDF D3 p. 6 — Contrazócalo cerámico (fuera de alcance V01/V02)",
        "aliases": ["contrazocalo ceramico", "zocalo ceramico"],
    },
    "ARQ-009": {
        "mo": 160.00, "mat": 475.00, "eq": 15.00, "merma": 0.0, "hh": 6.00,
        "norma": "PDF D3 pp. 6, 8 — Puerta de madera (por unidad; 0.90 × 2.10 m)",
        "aliases": ["puerta madera", "puerta contraplacada", "puerta d01"],
        "quantity_formula": "1",
        "applies_to": AppliesTo(
            categories=["Doors", "OST_Doors"],
            material_keywords=["madera"],
        ),
    },
    "ARQ-010": {
        "mo": 85.00, "mat": 285.00, "eq": 10.00, "merma": 0.0, "hh": 3.00,
        "norma": "PDF D3 pp. 6, 8, 10 — Ventana de aluminio y vidrio (área del vano: ancho × alto)",
        "aliases": ["ventana aluminio vidrio", "ventana sistema nova", "ventana w01"],
        "quantity_formula": "area_m2",
        "applies_to": AppliesTo(
            categories=["Windows", "OST_Windows"],
            material_keywords=["aluminio", "vidrio"],
        ),
    },
    "ARQ-011": {
        "mo": 18.00, "mat": 35.00, "eq": 2.00, "merma": 5.0, "hh": 0.70,
        "norma": "PDF D3 p. 6 — Impermeabilización de cubierta (fuera de alcance V01/V02)",
        "aliases": ["impermeabilizacion techo", "impermeabilizacion azotea"],
    },
    "SAN-001": {
        "mo": 8.00, "mat": 9.50, "eq": 0.50, "merma": 5.0, "hh": 0.30,
        "norma": "PDF D3 pp. 7-8 — Tubería de agua fría 1/2\" (longitud en m)",
        "aliases": ["tuberia agua fria 1/2", "tubo pvc agua 1/2", "red agua fria 1/2"],
        "quantity_formula": "length_m",
        "applies_to": AppliesTo(
            categories=["Pipes", "OST_PipeCurves"],
            material_keywords=["agua fría ½", "agua fria 1/2"],
        ),
    },
    "SAN-002": {
        "mo": 10.00, "mat": 14.20, "eq": 0.80, "merma": 5.0, "hh": 0.38,
        "norma": "PDF D3 pp. 7-8 — Tubería de agua fría 3/4\" (longitud en m)",
        "aliases": ["tuberia agua fria 3/4", "tubo pvc agua 3/4", "red agua fria 3/4"],
        "quantity_formula": "length_m",
        "applies_to": AppliesTo(
            categories=["Pipes", "OST_PipeCurves"],
            material_keywords=["agua fría ¾", "agua fria 3/4"],
        ),
    },
    "SAN-003": {
        "mo": 12.50, "mat": 18.50, "eq": 1.00, "merma": 5.0, "hh": 0.45,
        "norma": "PDF D3 pp. 7-8 — Tubería de desagüe 2\" (longitud en m)",
        "aliases": ["tuberia desague 2", "tubo pvc desague 2", "red desague 2"],
        "quantity_formula": "length_m",
        "applies_to": AppliesTo(
            categories=["Pipes", "OST_PipeCurves"],
            material_keywords=["desagüe 2", "desague 2"],
        ),
    },
    "SAN-004": {
        "mo": 19.00, "mat": 34.50, "eq": 1.50, "merma": 5.0, "hh": 0.65,
        "norma": "PDF D3 pp. 7-8 — Tubería de desagüe 4\" (longitud en m)",
        "aliases": ["tuberia desague 4", "tubo pvc desague 4", "red desague 4"],
        "quantity_formula": "length_m",
        "applies_to": AppliesTo(
            categories=["Pipes", "OST_PipeCurves"],
            material_keywords=["desagüe 4", "desague 4"],
        ),
    },
    "SAN-005": {
        "mo": 95.00, "mat": 375.00, "eq": 10.00, "merma": 0.0, "hh": 3.50,
        "norma": "PDF D3 pp. 7-8 — Inodoro (por unidad)",
        "aliases": ["inodoro loza", "aparato sanitario inodoro", "wc inodoro"],
        "quantity_formula": "1",
        "applies_to": AppliesTo(
            categories=["Plumbing Fixtures", "OST_PlumbingFixtures"],
            material_keywords=["inodoro"],
        ),
    },
    "SAN-006": {
        "mo": 75.00, "mat": 267.00, "eq": 8.00, "merma": 0.0, "hh": 2.80,
        "norma": "PDF D3 pp. 7-8 — Lavatorio (por unidad)",
        "aliases": ["lavatorio loza", "lavamanos", "aparato sanitario lavatorio"],
        "quantity_formula": "1",
        "applies_to": AppliesTo(
            categories=["Plumbing Fixtures", "OST_PlumbingFixtures"],
            material_keywords=["lavatorio"],
        ),
    },
    "SAN-007": {
        "mo": 85.00, "mat": 325.00, "eq": 10.00, "merma": 0.0, "hh": 3.00,
        "norma": "PDF D3 pp. 7-8 — Lavadero de cocina (por unidad)",
        "aliases": ["lavadero cocina acero inoxidable", "fregadero cocina"],
        "quantity_formula": "1",
        "applies_to": AppliesTo(
            categories=["Plumbing Fixtures", "OST_PlumbingFixtures"],
            material_keywords=["lavadero"],
        ),
    },
    "SAN-008": {
        "mo": 65.00, "mat": 208.00, "eq": 7.00, "merma": 0.0, "hh": 2.40,
        "norma": "PDF D3 pp. 7-8 — Ducha (por unidad)",
        "aliases": ["ducha cromada", "mezcladora ducha"],
        "quantity_formula": "1",
        "applies_to": AppliesTo(
            categories=["Plumbing Fixtures", "OST_PlumbingFixtures"],
            material_keywords=["ducha"],
        ),
    },
    "ELE-001": {
        "mo": 48.00, "mat": 59.00, "eq": 3.00, "merma": 3.0, "hh": 1.80,
        "norma": "PDF D3 pp. 7-8 — Salida de alumbrado (por punto; no duplicar con luminaria)",
        "aliases": ["salida alumbrado techo", "punto de luz", "centro de luz"],
        "quantity_formula": "length_m",
        "applies_to": AppliesTo(
            categories=["Electrical Fixtures", "OST_ElectricalFixtures"],
            material_keywords=["alumbrado"],
        ),
    },
    "ELE-002": {
        "mo": 52.00, "mat": 69.50, "eq": 3.50, "merma": 3.0, "hh": 2.00,
        "norma": "PDF D3 pp. 7-8, 10 — Salida de tomacorriente (por punto; 8 en V01 → 12 en V02)",
        "aliases": ["salida tomacorriente doble", "punto tomacorriente", "toma electrica"],
        "quantity_formula": "length_m",
        "applies_to": AppliesTo(
            categories=["Electrical Fixtures", "OST_ElectricalFixtures"],
            material_keywords=["tomacorriente"],
        ),
    },
    "ELE-003": {
        "mo": 38.00, "mat": 44.50, "eq": 2.50, "merma": 3.0, "hh": 1.40,
        "norma": "PDF D3 pp. 7-8 — Salida de interruptor (por punto)",
        "aliases": ["salida interruptor simple", "punto interruptor"],
        "quantity_formula": "length_m",
        "applies_to": AppliesTo(
            categories=["Electrical Fixtures", "OST_ElectricalFixtures"],
            material_keywords=["interruptor"],
        ),
    },
    "ELE-004": {
        "mo": 210.00, "mat": 620.00, "eq": 20.00, "merma": 0.0, "hh": 8.00,
        "norma": "PDF D3 pp. 7-8 — Tablero de distribución (por unidad)",
        "aliases": ["tablero distribucion electrico", "tablero general dpto"],
        "quantity_formula": "1",
        "applies_to": AppliesTo(
            categories=["Electrical Fixtures", "OST_ElectricalFixtures"],
            material_keywords=["tablero"],
        ),
    },
    "ELE-005": {
        "mo": 25.00, "mat": 68.00, "eq": 2.00, "merma": 0.0, "hh": 0.90,
        "norma": "PDF D3 pp. 7-8 — Luminaria LED (por unidad; distinta a salida de alumbrado)",
        "aliases": ["artefacto luminaria led", "panel led", "lampara led"],
        "quantity_formula": "length_m",
        "applies_to": AppliesTo(
            categories=["Electrical Fixtures", "OST_ElectricalFixtures"],
            material_keywords=["luminaria"],
        ),
    },
    "ELE-006": {
        "mo": 50.00, "mat": 67.00, "eq": 3.00, "merma": 3.0, "hh": 1.80,
        "norma": "PDF D3 pp. 7-8 — Salida de comunicaciones (por punto)",
        "aliases": ["salida comunicaciones data", "punto internet tv", "salida telecomunicaciones"],
        "quantity_formula": "length_m",
        "applies_to": AppliesTo(
            categories=["Electrical Fixtures", "OST_ElectricalFixtures"],
            material_keywords=["comunicaciones"],
        ),
    },
}


def build_desafio3_catalog(raw_catalog: list[dict]) -> list[APU]:
    by_code = {item["codigo"]: item for item in raw_catalog}
    apus: list[APU] = []
    for item in raw_catalog:
        code = item["codigo"]
        meta = APU_META[code]
        pu_official = Decimal(str(item["precio"])).quantize(Decimal("0.01"))
        mo = Decimal(str(meta["mo"])).quantize(Decimal("0.01"))
        mat = Decimal(str(meta["mat"])).quantize(Decimal("0.01"))
        eq = Decimal(str(meta["eq"])).quantize(Decimal("0.01"))
        assert mo + mat + eq == pu_official, f"{code}: {mo}+{mat}+{eq} != {pu_official}"

        ghosts = [
            GhostDependency(
                code=g_code,
                name=by_code[g_code]["descripcion"],
                formula=g_formula,
                unit=norm_unit(by_code[g_code]["unidad"]),
                condition=g_cond,
                assumption=g_assump,
            )
            for g_code, g_formula, g_cond, g_assump in meta.get("ghosts", [])
        ]

        apus.append(
            APU(
                code=code,
                name=item["descripcion"],
                unit=norm_unit(item["unidad"]),
                source=meta.get("source", "05_Catalogo_de_Partidas.xlsx / PDF D3 pp. 6-7 (nov-2026)"),
                unit_price_pen=pu_official,
                waste_factor_pct=float(meta["merma"]),
                labor_hours_per_unit=float(meta["hh"]),
                components=APUComponents(mano_obra_pen=mo, materiales_pen=mat, equipos_pen=eq),
                norm_reference=meta["norma"],
                aliases=meta["aliases"],
                quantity_formula=meta.get("quantity_formula"),
                applies_to=meta.get("applies_to"),
                ghost_dependencies=ghosts,
            )
        )
    return apus


# --------------------------------------------------------------------------- #
# 2. Conversión oficial V01 / V02 → SyncPayload KipuBIM (520 elementos c/u)
# --------------------------------------------------------------------------- #

# Cuadrantes de los 4 departamentos por piso (SW, SE, NW, NE) dentro de 15 × 24 m.
# Franja central de circulación: X ∈ [5.8, 9.2].
APARTMENT_QUADRANTS = {
    "D01": {"x0": 0.0, "x1": 5.8, "y0": 0.0, "y1": 12.0, "west": True, "south": True},
    "D02": {"x0": 9.2, "x1": 15.0, "y0": 0.0, "y1": 12.0, "west": False, "south": True},
    "D03": {"x0": 0.0, "x1": 5.8, "y0": 12.0, "y1": 24.0, "west": True, "south": False},
    "D04": {"x0": 9.2, "x1": 15.0, "y0": 12.0, "y1": 24.0, "west": False, "south": False},
}

PIPE_OFFSETS = {"S01": 0, "S02": 1, "S03": 2, "S04": 3}
PLUMB_OFFSETS = {"S05": 0, "S06": 1, "S07": 2, "S08": 3}
ELEC_OFFSETS = {"E01": 0, "E02": 1, "E03": 2, "E04": 3, "E05": 4, "E06": 5}


def _wall_m01_box(dept: str, z: float, length: float = 5.0, height: float = 2.6, t: float = 0.15):
    """M01 (5.0×2.6×0.15) en fachada Oeste (D01/D03) o Este (D02/D04), libre de columnas."""
    q = APARTMENT_QUADRANTS[dept]
    x_center = 0.25 if q["west"] else 14.75
    y0 = 0.50 if q["south"] else 18.50
    return (
        [r4(x_center - t / 2), r4(y0), r4(z)],
        [r4(x_center + t / 2), r4(y0 + length), r4(z + height)],
    )


def _wall_m02_box(dept: str, z: float, length: float = 3.8, height: float = 2.6, t: float = 0.15):
    """M02 (3.8×2.6×0.15) en fachada Sur (D01/D02) o Norte (D03/D04), libre de columnas."""
    q = APARTMENT_QUADRANTS[dept]
    y_center = 0.25 if q["south"] else 23.75
    x0 = 0.60 if q["west"] else 10.60
    return (
        [r4(x0), r4(y_center - t / 2), r4(z)],
        [r4(x0 + length), r4(y_center + t / 2), r4(z + height)],
    )


def _opening_box(dept: str, z: float, offset_y: float, width: float, z_sill: float, height: float):
    """Posiciona D01 o W01 dentro del muro M01 del departamento."""
    q = APARTMENT_QUADRANTS[dept]
    x_center = 0.25 if q["west"] else 14.75
    y0 = (0.50 if q["south"] else 18.50) + offset_y
    return (
        [r4(x_center - 0.08), r4(y0), r4(z + z_sill)],
        [r4(x_center + 0.08), r4(y0 + width), r4(z + z_sill + height)],
    )


def _floor_finish_box(dept: str, z: float, kind: str):
    """P01 (4.0×5.0=20 m²) y P02 (4.0×3.5=14 m²) dentro del cuadrante del departamento."""
    q = APARTMENT_QUADRANTS[dept]
    x0 = q["x0"] + 0.80
    if kind == "P01":
        y0 = q["y0"] + 1.00
        return [r4(x0), r4(y0), r4(z)], [r4(x0 + 4.0), r4(y0 + 5.0), r4(z + 0.02)]
    y0 = q["y0"] + 7.00
    return [r4(x0), r4(y0), r4(z)], [r4(x0 + 4.0), r4(y0 + 3.5), r4(z + 0.02)]


def _mep_box(dept: str, z: float, zone_y: float, idx: int, size_xy: float = 0.25, z_off: float = 0.4, h: float = 0.25):
    q = APARTMENT_QUADRANTS[dept]
    x0 = q["x0"] + 1.0 + idx * 0.55
    y0 = q["y0"] + zone_y
    return [r4(x0), r4(y0), r4(z + z_off)], [r4(x0 + size_xy), r4(y0 + size_xy), r4(z + z_off + h)]


def build_sync_payload(raw_elements: list[dict], version_label: str, timestamp: str) -> dict:
    """Convierte los 520 elementos oficiales (V01 o V02) al contrato SyncPayload."""
    # 1) Pre-calcular áreas de vanos vinculados a cada muro (id_anfitrion)
    hosted_by_wall: dict[str, list[dict]] = defaultdict(list)
    for rec in raw_elements:
        if rec.get("id_anfitrion"):
            hosted_by_wall[rec["id_anfitrion"]].append(rec)

    # 2) Pre-calcular proyección de vigas libres y columnas por nivel (para encofrado de losas EST-009)
    beam_proj_by_level: dict[int, float] = defaultdict(float)
    col_proj_by_level: dict[int, float] = defaultdict(float)
    for rec in raw_elements:
        fam = rec["familia"]
        niv = int(rec["nivel"])
        if fam == "Columna":
            col_proj_by_level[niv] += float(rec["longitud_m"]) * float(rec["ancho_m"])
        elif fam in ("Viga X", "Viga Y"):
            beam_proj_by_level[niv] += float(rec["longitud_m"]) * float(rec["ancho_m"])

    out_elements: list[dict] = []

    for rec in raw_elements:
        eid = rec["id"]
        esp = rec["especialidad"]
        fam = rec["familia"]
        niv = int(rec["nivel"])
        level = f"Nivel {niv}"
        dept = rec.get("departamento")
        z_floor = (niv - 1) * 3.0
        mat = clean_str(rec.get("material"))

        if fam == "Columna":
            cx, cy, z1 = float(rec["x1_m"]), float(rec["y1_m"]), float(rec["z1_m"])
            L, W, H = float(rec["longitud_m"]), float(rec["ancho_m"]), float(rec["altura_m"])
            vol = r6(L * W * H)
            lat = r6(2.0 * (L + W) * H)
            out_elements.append({
                "element_id": eid,
                "source_type": "bim_3d",
                "category": "Structural Columns",
                "family_name": f"Columna {rec['tipo']}",
                "type_name": f"{L:.2f}x{W:.2f}m",
                "level": level,
                "material": mat or "Concreto f'c 28 MPa",
                "geometry": {
                    "length_m": r4(L),
                    "width_m": r4(W),
                    "height_m": r4(H),
                    "area_m2": r6(L * W),
                    "lateral_area_m2": lat,
                    "volume_m3": vol,
                    "bbox_min": [r4(cx - L / 2), r4(cy - W / 2), r4(z1)],
                    "bbox_max": [r4(cx + L / 2), r4(cy + W / 2), r4(z1 + H)],
                },
                "hosted_elements": [],
                "parameters": {"rebar_modeled": False, "especialidad": esp, "tipo": rec["tipo"]},
            })

        elif fam in ("Viga X", "Viga Y"):
            x1, y1, z_top = float(rec["x1_m"]), float(rec["y1_m"]), float(rec["z1_m"])
            x2, y2 = float(rec["x2_m"]), float(rec["y2_m"])
            L = float(rec["longitud_m"])
            W = float(rec["ancho_m"])
            H = float(rec["altura_m"])
            slab_e = float(rec["espesor_m"])
            net_h = H - slab_e
            vol = r6(L * W * net_h)
            lat = r6(L * (W + 2.0 * net_h))
            mx, my = (x1 + x2) / 2.0, (y1 + y2) / 2.0
            if fam == "Viga X":
                bmin = [r4(mx - L / 2), r4(my - W / 2), r4(z_top - H)]
                bmax = [r4(mx + L / 2), r4(my + W / 2), r4(z_top - slab_e)]
            else:
                bmin = [r4(mx - W / 2), r4(my - L / 2), r4(z_top - H)]
                bmax = [r4(mx + W / 2), r4(my + L / 2), r4(z_top - slab_e)]
            out_elements.append({
                "element_id": eid,
                "source_type": "bim_3d",
                "category": "Structural Framing",
                "family_name": f"{fam} {rec['tipo']}",
                "type_name": f"{W:.2f}x{H:.2f}m",
                "level": level,
                "material": mat or "Concreto f'c 28 MPa",
                "geometry": {
                    "length_m": r4(L),
                    "width_m": r4(W),
                    "height_m": r4(H),
                    "thickness_m": r4(slab_e),
                    "lateral_area_m2": lat,
                    "volume_m3": vol,
                    "bbox_min": bmin,
                    "bbox_max": bmax,
                },
                "hosted_elements": [],
                "parameters": {
                    "rebar_modeled": False,
                    "especialidad": esp,
                    "tipo": rec["tipo"],
                    "slab_thickness_m": r4(slab_e),
                },
            })

        elif fam == "Losa":
            z_top = float(rec["z1_m"])
            slab_e = float(rec["espesor_m"])
            area_bruta = float(rec["area_bruta_m2"])
            area_huecos = float(rec["area_huecos_m2"])
            area_neta = r6(area_bruta - area_huecos)
            vol = r6(area_neta * slab_e)
            formwork_area = r6(area_neta - beam_proj_by_level[niv] - col_proj_by_level[niv])
            out_elements.append({
                "element_id": eid,
                "source_type": "bim_3d",
                "category": "Floors",
                "family_name": f"Losa {rec['tipo']}",
                "type_name": f"Losa maciza e={slab_e:.2f}m",
                "level": level,
                "material": mat or "Concreto f'c 28 MPa",
                "geometry": {
                    "length_m": 24.0,
                    "width_m": 15.0,
                    "thickness_m": r4(slab_e),
                    "area_m2": area_neta,
                    "lateral_area_m2": formwork_area,
                    "volume_m3": vol,
                    "bbox_min": [0.0, 0.0, r4(z_top - slab_e)],
                    "bbox_max": [15.0, 24.0, r4(z_top)],
                },
                "hosted_elements": [],
                "parameters": {
                    "rebar_modeled": False,
                    "especialidad": esp,
                    "tipo": rec["tipo"],
                    "area_bruta_m2": area_bruta,
                    "area_huecos_m2": area_huecos,
                },
            })

        elif fam == "Muro exterior":
            L = float(rec["longitud_m"])
            H = float(rec["altura_m"])
            t = float(rec["espesor_m"])
            gross_area = L * H
            hosted = hosted_by_wall.get(eid, [])
            openings_area = sum(float(h["ancho_m"]) * float(h["altura_m"]) for h in hosted)
            net_area = r6(gross_area - openings_area)
            is_m01 = eid.endswith("-M01")
            bmin, bmax = _wall_m01_box(dept, z_floor, L, H, t) if is_m01 else _wall_m02_box(dept, z_floor, L, H, t)
            out_elements.append({
                "element_id": eid,
                "source_type": "bim_3d",
                "category": "Walls",
                "family_name": "Muro exterior M01" if is_m01 else "Muro exterior M02",
                "type_name": f"Ladrillo e={t:.2f}m",
                "level": level,
                "material": mat or "Ladrillo",
                "geometry": {
                    "length_m": r4(L),
                    "height_m": r4(H),
                    "thickness_m": r4(t),
                    "area_m2": net_area,
                    "lateral_area_m2": r6(2.0 * net_area),
                    "volume_m3": r6(net_area * t),
                    "bbox_min": bmin,
                    "bbox_max": bmax,
                },
                "hosted_elements": [h["id"] for h in hosted],
                "parameters": {
                    "especialidad": esp,
                    "departamento": dept,
                    "gross_area_m2": r4(gross_area),
                    "openings_area_m2": r4(openings_area),
                },
            })

        elif fam == "Puerta":
            W = float(rec["ancho_m"])
            H = float(rec["altura_m"])
            bmin, bmax = _opening_box(dept, z_floor, offset_y=0.50, width=W, z_sill=0.0, height=H)
            out_elements.append({
                "element_id": eid,
                "source_type": "bim_3d",
                "category": "Doors",
                "family_name": "Puerta D01",
                "type_name": f"{W:.2f}x{H:.2f}m",
                "level": level,
                "material": mat or "Madera",
                "geometry": {
                    "width_m": r4(W),
                    "height_m": r4(H),
                    "area_m2": r6(W * H),
                    "bbox_min": bmin,
                    "bbox_max": bmax,
                },
                "hosted_elements": [],
                "parameters": {
                    "count": int(rec["cantidad"] or 1),
                    "host_id": rec["id_anfitrion"],
                    "especialidad": esp,
                    "departamento": dept,
                },
            })

        elif fam == "Ventana":
            W = float(rec["ancho_m"])
            H = float(rec["altura_m"])
            bmin, bmax = _opening_box(dept, z_floor, offset_y=2.20, width=W, z_sill=0.90, height=H)
            out_elements.append({
                "element_id": eid,
                "source_type": "bim_3d",
                "category": "Windows",
                "family_name": "Ventana W01",
                "type_name": f"{W:.2f}x{H:.2f}m",
                "level": level,
                "material": mat or "Aluminio y vidrio",
                "geometry": {
                    "width_m": r4(W),
                    "height_m": r4(H),
                    "area_m2": r6(W * H),
                    "bbox_min": bmin,
                    "bbox_max": bmax,
                },
                "hosted_elements": [],
                "parameters": {
                    "host_id": rec["id_anfitrion"],
                    "especialidad": esp,
                    "departamento": dept,
                },
            })

        elif fam in ("Piso sala-comedor", "Piso dormitorio"):
            area = float(rec["area_bruta_m2"])
            kind = "P01" if eid.endswith("-P01") else "P02"
            bmin, bmax = _floor_finish_box(dept, z_floor, kind)
            out_elements.append({
                "element_id": eid,
                "source_type": "bim_3d",
                "category": "Floors",
                "family_name": f"{fam} {kind}",
                "type_name": mat or "Cerámico",
                "level": level,
                "material": mat or "Cerámico",
                "geometry": {
                    "area_m2": r4(area),
                    "thickness_m": 0.02,
                    "volume_m3": r6(area * 0.02),
                    "bbox_min": bmin,
                    "bbox_max": bmax,
                },
                "hosted_elements": [],
                "parameters": {"especialidad": esp, "departamento": dept, "finish_code": kind},
            })

        elif esp == "SAN" and rec.get("longitud_m") is not None:
            # Tuberías S01..S04
            L = float(rec["longitud_m"])
            suffix = eid.split("-")[-1]
            bmin, bmax = _mep_box(dept, z_floor, zone_y=6.20, idx=PIPE_OFFSETS[suffix], size_xy=0.20, z_off=0.10, h=0.10)
            out_elements.append({
                "element_id": eid,
                "source_type": "bim_3d",
                "category": "Pipes",
                "family_name": f"Tubería {fam}",
                "type_name": suffix,
                "level": level,
                "material": f"PVC {fam}",
                "geometry": {
                    "length_m": r4(L),
                    "bbox_min": bmin,
                    "bbox_max": bmax,
                },
                "hosted_elements": [],
                "parameters": {"especialidad": esp, "departamento": dept},
            })

        elif esp == "SAN":
            # Aparatos sanitarios S05..S08
            cnt = int(rec["cantidad"] or 1)
            suffix = eid.split("-")[-1]
            bmin, bmax = _mep_box(dept, z_floor, zone_y=6.60, idx=PLUMB_OFFSETS[suffix], size_xy=0.40, z_off=0.0, h=0.80)
            out_elements.append({
                "element_id": eid,
                "source_type": "bim_3d",
                "category": "Plumbing Fixtures",
                "family_name": fam,
                "type_name": suffix,
                "level": level,
                "material": f"Aparato sanitario — {fam}",
                "geometry": {
                    "bbox_min": bmin,
                    "bbox_max": bmax,
                },
                "hosted_elements": [],
                "parameters": {"count": cnt, "especialidad": esp, "departamento": dept},
            })

        elif esp == "ELE":
            # Salidas y equipos eléctricos E01..E06
            cnt = int(rec["cantidad"] or 1)
            suffix = eid.split("-")[-1]
            bmin, bmax = _mep_box(dept, z_floor, zone_y=11.00, idx=ELEC_OFFSETS[suffix], size_xy=0.20, z_off=1.20, h=0.20)
            out_elements.append({
                "element_id": eid,
                "source_type": "bim_3d",
                "category": "Electrical Fixtures",
                "family_name": fam,
                "type_name": suffix,
                "level": level,
                "material": f"Instalación eléctrica — {fam}",
                "geometry": {
                    "length_m": float(cnt),
                    "bbox_min": bmin,
                    "bbox_max": bmax,
                },
                "hosted_elements": [],
                "parameters": {
                    "count": cnt,
                    "unit_kind": norm_unit(rec.get("unidad_cantidad") or "pto"),
                    "especialidad": esp,
                    "departamento": dept,
                },
            })
        else:
            raise ValueError(f"Elemento no reconocido: {rec}")

    return {
        "project_id": PROJECT_ID,
        "version": version_label,
        "source": SOURCE_TAG,
        "timestamp": timestamp,
        "elements": out_elements,
    }


# --------------------------------------------------------------------------- #
# 3. Planos DXF R2010 (plano_desafio3_n1.dxf y plano_desafio3_n2.dxf)
# --------------------------------------------------------------------------- #

def _add_rect(msp, layer: str, x0: float, y0: float, x1: float, y1: float) -> None:
    msp.add_lwpolyline(
        [(x0, y0), (x1, y0), (x1, y1), (x0, y1)],
        close=True,
        dxfattribs={"layer": layer},
    )


def write_floor_dxf(path: Path, payload: dict, level_name: str, title: str) -> None:
    """Genera plano DXF R2010 en metros, origen (0,0), con capas COLUMNAS, LOSAS y MUROS."""
    doc = ezdxf.new("R2010", setup=True)
    doc.header["$INSUNITS"] = 6  # metros
    for layer_name, color in (("COLUMNAS", 5), ("LOSAS", 8), ("MUROS", 1), ("COTAS", 2)):
        doc.layers.add(layer_name, color=color)
    msp = doc.modelspace()

    # Contorno de losa 15×24 m (CCW) con puentes a los dos huecos oficiales (CW):
    # Escalera: X 5.8–8.0, Y 9.0–15.0 (13.20 m²)
    # Ascensor: X 5.8–7.8, Y 17.2–19.2 (4.00 m²)
    # Área neta exacta por fórmula de Gauss (shoelace) = 360.0 - 17.2 = 342.80 m².
    slab_poly = [
        (0.0, 0.0), (15.0, 0.0), (15.0, 24.0), (0.0, 24.0),
        (0.0, 19.2), (5.8, 19.2), (7.8, 19.2), (7.8, 17.2), (5.8, 17.2), (5.8, 19.2), (0.0, 19.2),
        (0.0, 15.0), (5.8, 15.0), (8.0, 15.0), (8.0, 9.0), (5.8, 9.0), (5.8, 15.0), (0.0, 15.0),
    ]
    msp.add_lwpolyline(slab_poly, close=True, dxfattribs={"layer": "LOSAS"})

    for el in payload["elements"]:
        if el["level"] != level_name:
            continue
        cat = el["category"]
        if cat not in ("Structural Columns", "Walls"):
            continue
        (x0, y0, _), (x1, y1, _) = el["geometry"]["bbox_min"], el["geometry"]["bbox_max"]
        layer = "COLUMNAS" if cat == "Structural Columns" else "MUROS"
        _add_rect(msp, layer, x0, y0, x1, y1)

    msp.add_text(title, height=0.35, dxfattribs={"layer": "COTAS"}).set_placement((0.0, -1.2))
    doc.saveas(path)


# --------------------------------------------------------------------------- #
# 4. Cronograma F1..F4 (cronograma_desafio3.xlsx)
# --------------------------------------------------------------------------- #

def write_cronograma_xlsx(path: Path) -> None:
    wb = Workbook()
    ws = wb.active
    ws.title = "Cronograma"
    header_fill = PatternFill("solid", start_color="1F4E5F", end_color="1F4E5F")
    header_font = Font(name="Arial", size=10, bold=True, color="FFFFFF")
    body_font = Font(name="Arial", size=10)
    border = Border(bottom=Side(style="thin", color="D0D7DE"))

    headers = ["Fase", "Nombre", "Semana inicio", "Duración (semanas)"]
    ws.append(headers)
    for col_idx in range(1, len(headers) + 1):
        cell = ws.cell(row=1, column=col_idx)
        cell.fill = header_fill
        cell.font = header_font
        cell.alignment = Alignment(horizontal="center", vertical="center")

    rows = [
        ("F1", "Fase 1 · Estructuras (Columnas, Vigas y Losas N1–N4)", 1, 13),
        ("F2", "Fase 2 · Albañilería y Vanos (Muros M01/M02, Puertas y Ventanas)", 6, 10),
        ("F3", "Fase 3 · Instalaciones (SAN / ELE N1–N4)", 7, 11),
        ("F4", "Fase 4 · Acabados y Pintura (Tarrajeos, Pisos y Pintura)", 9, 12),
    ]
    for r_idx, row in enumerate(rows, start=2):
        ws.append(list(row))
        for c_idx in range(1, len(headers) + 1):
            c = ws.cell(row=r_idx, column=c_idx)
            c.font = body_font
            c.border = border
            if c_idx >= 3:
                c.alignment = Alignment(horizontal="right")

    ws.column_dimensions["A"].width = 10
    ws.column_dimensions["B"].width = 62
    ws.column_dimensions["C"].width = 16
    ws.column_dimensions["D"].width = 20
    wb.save(path)


# --------------------------------------------------------------------------- #
# 5. Presupuesto de control independiente V01 (presupuesto_control_desafio3.xlsx)
# --------------------------------------------------------------------------- #

def compute_independent_v01_control(raw_data: dict) -> list[dict]:
    """Calcula independientemente el presupuesto V01 desde las reglas de 01_Datos_del_Desafio_3.pdf."""
    v01 = raw_data["versiones"]["V01"]
    cat_by_code = {c["codigo"]: c for c in raw_data["catalogo"]}

    hosted_by_wall: dict[str, list[dict]] = defaultdict(list)
    for e in v01:
        if e.get("id_anfitrion"):
            hosted_by_wall[e["id_anfitrion"]].append(e)

    qty_by_code: dict[str, Decimal] = defaultdict(lambda: Decimal("0"))
    beam_proj_by_level: dict[int, Decimal] = defaultdict(lambda: Decimal("0"))
    col_proj_by_level: dict[int, Decimal] = defaultdict(lambda: Decimal("0"))

    # Primera pasada para proyecciones de vigas y columnas por nivel
    for e in v01:
        niv = int(e["nivel"])
        if e["familia"] == "Columna":
            col_proj_by_level[niv] += Decimal(str(e["longitud_m"])) * Decimal(str(e["ancho_m"]))
        elif e["familia"] in ("Viga X", "Viga Y"):
            beam_proj_by_level[niv] += Decimal(str(e["longitud_m"])) * Decimal(str(e["ancho_m"]))

    for e in v01:
        fam = e["familia"]
        esp = e["especialidad"]
        if fam == "Columna":
            L = Decimal(str(e["longitud_m"]))
            W = Decimal(str(e["ancho_m"]))
            H = Decimal(str(e["altura_m"]))
            vol = L * W * H
            qty_by_code["EST-003"] += vol
            qty_by_code["EST-007"] += Decimal("2") * (L + W) * H
            qty_by_code["EST-006"] += vol * Decimal("120")
        elif fam in ("Viga X", "Viga Y"):
            L = Decimal(str(e["longitud_m"]))
            W = Decimal(str(e["ancho_m"]))
            H = Decimal(str(e["altura_m"]))
            es = Decimal(str(e["espesor_m"]))
            net_h = H - es
            vol = L * W * net_h
            qty_by_code["EST-004"] += vol
            qty_by_code["EST-008"] += L * (W + Decimal("2") * net_h)
            qty_by_code["EST-006"] += vol * Decimal("140")
        elif fam == "Losa":
            niv = int(e["nivel"])
            area_neta = Decimal(str(e["area_bruta_m2"])) - Decimal(str(e["area_huecos_m2"]))
            es = Decimal(str(e["espesor_m"]))
            vol = area_neta * es
            qty_by_code["EST-005"] += vol
            qty_by_code["EST-009"] += area_neta - beam_proj_by_level[niv] - col_proj_by_level[niv]
            qty_by_code["EST-006"] += vol * Decimal("90")
        elif fam == "Muro exterior":
            gross = Decimal(str(e["longitud_m"])) * Decimal(str(e["altura_m"]))
            vanos = sum(
                (Decimal(str(h["ancho_m"])) * Decimal(str(h["altura_m"])) for h in hosted_by_wall.get(e["id"], [])),
                Decimal("0"),
            )
            net_area = gross - vanos
            qty_by_code["ARQ-001"] += net_area
            qty_by_code["ARQ-002"] += net_area
            qty_by_code["ARQ-003"] += net_area
            qty_by_code["ARQ-004"] += net_area
            qty_by_code["ARQ-005"] += net_area
        elif fam == "Puerta":
            qty_by_code["ARQ-009"] += Decimal(str(e["cantidad"]))
        elif fam == "Ventana":
            qty_by_code["ARQ-010"] += Decimal(str(e["ancho_m"])) * Decimal(str(e["altura_m"]))
        elif fam in ("Piso sala-comedor", "Piso dormitorio"):
            code = "ARQ-007" if (e.get("material") or "").lower().startswith("porcelan") else "ARQ-006"
            qty_by_code[code] += Decimal(str(e["area_bruta_m2"]))
        elif esp == "SAN":
            san_map = {
                "S01": ("SAN-001", "longitud_m"),
                "S02": ("SAN-002", "longitud_m"),
                "S03": ("SAN-003", "longitud_m"),
                "S04": ("SAN-004", "longitud_m"),
                "S05": ("SAN-005", "cantidad"),
                "S06": ("SAN-006", "cantidad"),
                "S07": ("SAN-007", "cantidad"),
                "S08": ("SAN-008", "cantidad"),
            }
            sfx = e["id"].split("-")[-1]
            code, field = san_map[sfx]
            qty_by_code[code] += Decimal(str(e[field]))
        elif esp == "ELE":
            ele_map = {
                "E01": "ELE-001", "E02": "ELE-002", "E03": "ELE-003",
                "E04": "ELE-004", "E05": "ELE-005", "E06": "ELE-006",
            }
            sfx = e["id"].split("-")[-1]
            qty_by_code[ele_map[sfx]] += Decimal(str(e["cantidad"]))

    order = [c["codigo"] for c in raw_data["catalogo"] if c["codigo"] in qty_by_code]
    rows: list[dict] = []
    for code in order:
        c = cat_by_code[code]
        q = qty_by_code[code].quantize(Decimal("0.0001"), rounding=ROUND_HALF_UP)
        pu = Decimal(str(c["precio"])).quantize(Decimal("0.01"))
        parcial = money(q * pu)
        rows.append({
            "codigo": code,
            "descripcion": c["descripcion"],
            "unidad": norm_unit(c["unidad"]),
            "metrado": q,
            "precio": pu,
            "parcial": parcial,
        })
    return rows


def write_control_xlsx(path: Path, control_rows: list[dict]) -> dict[str, Decimal]:
    wb = Workbook()
    ws = wb.active
    ws.title = "Presupuesto Control V01"

    title_font = Font(name="Arial", size=12, bold=True, color="1F4E5F")
    sub_font = Font(name="Arial", size=10, italic=True, color="4B5563")
    header_fill = PatternFill("solid", start_color="1F4E5F", end_color="1F4E5F")
    header_font = Font(name="Arial", size=10, bold=True, color="FFFFFF")
    body_font = Font(name="Arial", size=10)
    bold_font = Font(name="Arial", size=10, bold=True)
    summary_fill = PatternFill("solid", start_color="EEF2F6", end_color="EEF2F6")
    total_fill = PatternFill("solid", start_color="D9EAF2", end_color="D9EAF2")

    ws.append(["PRESUPUESTO DE CONTROL INDEPENDIENTE — DESAFÍO 3 (VERSIÓN V01)"])
    ws["A1"].font = title_font
    ws.append(["Edificio Multifamiliar 4 Pisos (Cerro Colorado, Arequipa) — Reglas oficiales 01_Datos_del_Desafio_3.pdf"])
    ws["A2"].font = sub_font
    ws.append([])

    headers = ["Código", "Descripción", "Unidad", "Metrado", "Precio unitario", "Parcial"]
    ws.append(headers)
    for c_idx in range(1, 7):
        cell = ws.cell(row=4, column=c_idx)
        cell.fill = header_fill
        cell.font = header_font
        cell.alignment = Alignment(horizontal="center", vertical="center")

    costo_directo = Decimal("0")
    for idx, r in enumerate(control_rows, start=5):
        costo_directo += r["parcial"]
        ws.append([
            r["codigo"],
            r["descripcion"],
            r["unidad"],
            float(r["metrado"]),
            float(r["precio"]),
            float(r["parcial"]),
        ])
        for c_idx in range(1, 7):
            c = ws.cell(row=idx, column=c_idx)
            c.font = body_font
            if c_idx == 4:
                c.number_format = "#,##0.0000"
            elif c_idx in (5, 6):
                c.number_format = "#,##0.00"

    gg = money(costo_directo * Decimal("0.10"))
    utilidad = money(costo_directo * Decimal("0.08"))
    subtotal = costo_directo + gg + utilidad
    igv = money(subtotal * Decimal("0.18"))
    total_general = subtotal + igv

    ws.append([])
    summary_items = [
        ("Costo Directo (CD)", costo_directo, summary_fill),
        ("Gastos Generales (10 % CD)", gg, summary_fill),
        ("Utilidad (8 % CD)", utilidad, summary_fill),
        ("Subtotal (sin IGV)", subtotal, summary_fill),
        ("IGV (18 % Subtotal)", igv, summary_fill),
        ("PRESUPUESTO TOTAL (con IGV)", total_general, total_fill),
    ]
    for label, amount, fill in summary_items:
        row_num = ws.max_row + 1
        # Metrado queda en blanco para que read_budget_rows ignore las filas de resumen.
        ws.append([None, label, None, None, None, float(amount)])
        for c_idx in range(1, 7):
            cell = ws.cell(row=row_num, column=c_idx)
            cell.font = bold_font
            cell.fill = fill
            if c_idx == 6:
                cell.number_format = "#,##0.00"

    ws.column_dimensions["A"].width = 12
    ws.column_dimensions["B"].width = 44
    ws.column_dimensions["C"].width = 10
    ws.column_dimensions["D"].width = 14
    ws.column_dimensions["E"].width = 16
    ws.column_dimensions["F"].width = 16
    wb.save(path)

    return {
        "costo_directo": costo_directo,
        "gastos_generales": gg,
        "utilidad": utilidad,
        "subtotal": subtotal,
        "igv": igv,
        "total_general": total_general,
    }


# --------------------------------------------------------------------------- #
# 6. Libro completo del equipo (kipubim_datos_desafio3.xlsx)
# --------------------------------------------------------------------------- #

LABELED_DESAFIO3 = [
    ("EXCAV. MANUAL ZANJAS CIMENTACION", "m3", "EST-001"),
    ("Excavacion manual terreno normal", "M3", "EST-001"),
    ("C°A° CIMENTACIONES F'C=28 MPA", "m3", "EST-002"),
    ("Concreto en cimentacion armada", "m³", "EST-002"),
    ("CONC. COLUMNAS F'C 28 MPA", "m3", "EST-003"),
    ("Concreto armado en columnas C-01", "M3", "EST-003"),
    ("C°A° en pilares estructurales", "m³", "EST-003"),
    ("CONC. VIGAS F'C=28 MPA", "m3", "EST-004"),
    ("Concreto en vigas peraltadas V-01", "m³", "EST-004"),
    ("Vigas: concreto armado fc 28 MPa", "M3", "EST-004"),
    ("CONCRETO EN LOSAS MACIZAS L-01", "m3", "EST-005"),
    ("Conc. losas elevadas e=20cm", "m³", "EST-005"),
    ("ACERO CORRUGADO DE REFUERZO FY=4200", "kg", "EST-006"),
    ("Fierro corrugado en estructura", "KG", "EST-006"),
    ("Acero estructural estimado por cuantia", "kg", "EST-006"),
    ("ENCOF. Y DESENCOF. COLUMNAS", "m2", "EST-007"),
    ("Encofrado normal de columnas", "m²", "EST-007"),
    ("ENCOF. VIGAS DE CONCRETO", "m2", "EST-008"),
    ("Encofrado y desencofrado en vigas", "m²", "EST-008"),
    ("ENCOFRADO DE LOSAS ELEVADAS", "m2", "EST-009"),
    ("Encof. techo macizo", "m²", "EST-009"),
    ("MURO LADRILLO ARCILLA E=15CM", "m2", "ARQ-001"),
    ("Albañileria muro exterior 15 cm", "m²", "ARQ-001"),
    ("TARRAJEO INTERIOR EN MUROS", "m2", "ARQ-002"),
    ("Revoque frotachado cara interior", "m²", "ARQ-002"),
    ("TARRAJEO EXTERIOR FACHADA", "m2", "ARQ-003"),
    ("Tarr. exterior muros", "m²", "ARQ-003"),
    ("PINTURA LATEX INTERIOR 2 MANOS", "m2", "ARQ-004"),
    ("Pint. muros interiores", "m²", "ARQ-004"),
    ("PINTURA EXTERIOR FACHADA", "m2", "ARQ-005"),
    ("PISO CERAMICO SALA COMEDOR", "m2", "ARQ-006"),
    ("Ceramico para piso dormitorio", "m²", "ARQ-006"),
    ("PISO PORCELANATO 60X60", "m2", "ARQ-007"),
    ("CONTRAZOCALO CERAMICO H=10CM", "m", "ARQ-008"),
    ("PUERTA DE MADERA CONTRAPLACADA D01", "und", "ARQ-009"),
    ("VENTANA ALUMINIO Y VIDRIO W01", "m2", "ARQ-010"),
    ("IMPERMEABILIZACION CUBIERTA AZOTEA", "m2", "ARQ-011"),
    ("TUBERIA PVC AGUA FRIA 1/2 PULG", "m", "SAN-001"),
    ("TUBERIA PVC AGUA FRIA 3/4 PULG", "m", "SAN-002"),
    ("TUBERIA PVC DESAGUE 2 PULG", "m", "SAN-003"),
    ("TUBERIA PVC DESAGUE 4 PULG", "m", "SAN-004"),
    ("APARATO SANITARIO INODORO", "und", "SAN-005"),
    ("LAVATORIO DE LOZA CON GRIFERIA", "und", "SAN-006"),
    ("LAVADERO DE COCINA ACERO INOX", "und", "SAN-007"),
    ("DUCHA CROMADA COMPLETA", "und", "SAN-008"),
    ("SALIDA DE ALUMBRADO TECHO", "pto", "ELE-001"),
    ("SALIDA DE TOMACORRIENTE DOBLE", "pto", "ELE-002"),
    ("SALIDA DE INTERRUPTOR SIMPLE", "pto", "ELE-003"),
    ("TABLERO DE DISTRIBUCION ELECTRICO", "und", "ELE-004"),
    ("ARTEFACTO LUMINARIA LED", "und", "ELE-005"),
    ("SALIDA DE COMUNICACIONES DATA", "pto", "ELE-006"),
]


def write_team_workbook(
    path: Path,
    apus: list[APU],
    control_rows: list[dict],
    audit_records: list[dict],
) -> None:
    wb = libro_vacio()

    # 1-3) APUs, Fantasmas y Mapeo desde filas_catalogo
    cat_rows = filas_catalogo(apus)
    for hoja, filas in cat_rows.items():
        escribir_filas(wb, hoja, filas)

    # 4) Descripciones reales (51 >= 40 para validación sin avisos)
    escribir_filas(
        wb,
        F.DESCRIPCIONES,
        [{"descripcion": d, "unidad": u, "codigo": c} for d, u, c in LABELED_DESAFIO3],
    )

    # 5) Errores sembrados (los 5 oficiales de 07_Presupuesto_con_Errores.xlsx + fantasmas)
    escribir_filas(
        wb,
        F.ERRORES,
        [
            {
                "id": "ERR-01", "version": "v1", "tipo": "Duplicidad",
                "donde": "Presupuesto Excel", "element_id": "N1-D01-M01", "partida": "ARQ-001",
                "descripcion": "Registro N1-D01-M01 (ARQ-001, 9.31 m2) cobrado dos veces en 07_Presupuesto_con_Errores.xlsx.",
                "esperado": "Alerta de registro/partida duplicada en filas 2 y 3 (9.31 m2 × S/ 95.00).",
                "impacto": 884.45, "calculo": "9.31 m2 × S/ 95.00",
            },
            {
                "id": "ERR-02", "version": "v1", "tipo": "Familia o capa mal nombrada",
                "donde": "Presupuesto Excel", "element_id": "N1-D01-M02", "partida": "ARQ-001",
                "descripcion": "Registro N1-D01-M02 sin código de partida en 07_Presupuesto_con_Errores.xlsx (fila 4).",
                "esperado": "Alerta de línea sin código / clasificación IA sugerida como ARQ-001.",
                "impacto": 938.60, "calculo": "9.88 m2 × S/ 95.00 (requiere asignación de ARQ-001)",
            },
            {
                "id": "ERR-03", "version": "v1", "tipo": "Familia o capa mal nombrada",
                "donde": "Presupuesto Excel", "element_id": "C-N1-A1", "partida": "EST-003",
                "descripcion": "Registro C-N1-A1 (EST-003) declarado con unidad m² en lugar de m³ (fila 5).",
                "esperado": "Alerta de inconsistencia de unidad (m² vs m³ del catálogo EST-003).",
                "impacto": 228.48, "calculo": "0.448 m3 × S/ 510.00 (unidad incorrecta m2)",
            },
            {
                "id": "ERR-04", "version": "v1", "tipo": "Duplicidad",
                "donde": "Presupuesto Excel", "element_id": "N1-D01-P01", "partida": "ARQ-006",
                "descripcion": "Registro N1-D01-P01 (ARQ-006) con P.U. inflado 10× (S/ 850 en vez de S/ 85, fila 6).",
                "esperado": "Alerta de precio unitario atípico: S/ 850.00 vs S/ 85.00 del catálogo.",
                "impacto": 15300.00, "calculo": "20 m2 × (S/ 850.00 - S/ 85.00)",
            },
            {
                "id": "ERR-05", "version": "v1", "tipo": "Desfase 2D/3D",
                "donde": "Presupuesto Excel", "element_id": "N1-D01-D01", "partida": "ARQ-009",
                "descripcion": "Registro N1-D01-D01 (ARQ-009) con error aritmético: 1 × S/ 650 declarado como S/ 560 (fila 7).",
                "esperado": "Alerta de error aritmético en parcial declarado (S/ 560 vs S/ 650).",
                "impacto": 90.00, "calculo": "S/ 650.00 - S/ 560.00",
            },
            {
                "id": "ERR-06", "version": "v1", "tipo": "Partida fantasma",
                "donde": "Presupuesto Excel", "partida": "EST-006",
                "descripcion": "El presupuesto preliminar omite el acero de refuerzo estimado (120/140/90 kg/m3).",
                "esperado": "Alerta de partida fantasma EST-006 por 38,719.68 kg.",
                "impacto": 251677.92, "calculo": "38,719.68 kg × S/ 6.50",
            },
            {
                "id": "ERR-07", "version": "v1", "tipo": "Partida fantasma",
                "donde": "Presupuesto Excel", "partida": "EST-007",
                "descripcion": "El presupuesto preliminar omite el encofrado de columnas.",
                "esperado": "Alerta de partida fantasma EST-007 por 358.40 m2.",
                "impacto": 30464.00, "calculo": "358.40 m2 × S/ 85.00",
            },
            {
                "id": "ERR-08", "version": "v1", "tipo": "Partida fantasma",
                "donde": "Presupuesto Excel", "partida": "ARQ-002",
                "descripcion": "El presupuesto preliminar omite tarrajeo interior sobre área neta de muros.",
                "esperado": "Alerta de partida fantasma ARQ-002 por 307.04 m2.",
                "impacto": 11667.52, "calculo": "307.04 m2 × S/ 38.00",
            },
        ],
    )

    # 6) Escenarios (incluyendo Acero +10.77% y Cerámico → Porcelanato)
    escribir_filas(
        wb,
        F.ESCENARIOS,
        [
            {
                "id": "ESC-01",
                "nombre": "Alza del acero V01→V02 (S/ 6.50 → S/ 7.20/kg)",
                "tipo": "Variación de precio",
                "partida": "EST-006",
                "componente": "Precio unitario completo",
                "variacion": 10.77,
                "supuesto": "Actualización oficial de precio del acero de refuerzo en V02: +S/ 0.70/kg (+10.77 %).",
                "fuente": "PDF Datos del Desafío 3 p. 10 / 08_Modificaciones_del_Proyecto.xlsx",
            },
            {
                "id": "ESC-02",
                "nombre": "Cambio piso cerámico a porcelanato (ARQ-006 → ARQ-007)",
                "tipo": "Alternativa constructiva",
                "partida": "ARQ-006",
                "alternativa": "ARQ-007",
                "supuesto": "Evaluación de reemplazo completo de piso cerámico (S/ 85/m2) por porcelanato (S/ 125/m2).",
                "fuente": "PDF Datos del Desafío 3 p. 10 / 06_APU.xlsx",
            },
            {
                "id": "ESC-03",
                "nombre": "Sensibilidad inflacionaria general de materiales (+8 %)",
                "tipo": "Variación de precio",
                "partida": "TODAS",
                "componente": "Materiales",
                "variacion": 8.0,
                "supuesto": "Escenario de estrés de +8 % sobre el componente materiales en todas las partidas.",
                "fuente": "Análisis de sensibilidad KipuBIM 5D (supuesto académico)",
            },
            {
                "id": "ESC-04",
                "nombre": "Sensibilidad concreto en losas por alza de cemento (+12 % mat.)",
                "tipo": "Variación de precio",
                "partida": "EST-005",
                "componente": "Materiales",
                "variacion": 12.0,
                "supuesto": "Sensibilidad hipotética asociada al cemento (S/ 30 → S/ 34/bolsa; no aplicada automáticamente a precios cerrados).",
                "fuente": "PDF Datos del Desafío 3 p. 10 (cambio opcional)",
            },
        ],
    )

    # 7) KPIs oficiales (PDF p. 11)
    escribir_filas(
        wb,
        F.KPIS,
        [
            {
                "kpi": "Precisión de metrado",
                "que_mide": "Diferencia porcentual frente al presupuesto de control independiente",
                "calculo": "Valor absoluto de (Total KipuBIM menos Total Control) dividido entre Total Control",
                "unidad": "%",
                "fuente": "PDF Datos del Desafío 3 p. 11 — Contraste independiente",
            },
            {
                "kpi": "Productividad de actualización",
                "que_mide": "Reducción de tiempo al recalcular cambios V01 a V02",
                "calculo": "Horas de actualización manual menos minutos con KipuBIM 5D",
                "unidad": "horas",
                "fuente": "PDF Datos del Desafío 3 p. 11 — Productividad",
            },
            {
                "kpi": "Trazabilidad completa",
                "que_mide": "Porcentaje de líneas presupuestales con ID de elemento, regla, partida y APU",
                "calculo": "Líneas con traza completa dividido entre total de líneas del presupuesto",
                "unidad": "%",
                "fuente": "PDF Datos del Desafío 3 p. 11 — Trazabilidad",
            },
            {
                "kpi": "Impacto auditado",
                "que_mide": "Monto en soles de errores, omisiones y duplicidades detectadas",
                "calculo": "Suma del impacto estimado de las alertas verificadas por el auditor",
                "unidad": "S/",
                "fuente": "PDF Datos del Desafío 3 p. 11 — Auditoría",
            },
            {
                "kpi": "Separación cantidad vs. precio",
                "que_mide": "Descomposición del delta V01 a V02 en efecto cantidad, precio y reclasificación",
                "calculo": "Delta geométrico (Budget Diff) más delta de precio (Escenario acero +10.77 %)",
                "unidad": "S/",
                "fuente": "PDF Datos del Desafío 3 p. 11 — Actualización",
            },
        ],
    )

    # 8) Costo de no usar BIM
    escribir_filas(
        wb,
        F.NO_BIM,
        [
            {
                "supuesto": "Recargo por corregir errores u omisiones de metrado como adenda en obra",
                "valor": 1.5,
                "unidad": "veces el costo original",
                "fuente": "Referencia académica de gestión de cambios en obra (KipuBIM 5D)",
            },
            {
                "supuesto": "Gastos generales sobre costo directo",
                "valor": 10.0,
                "unidad": "% del costo directo",
                "fuente": "PDF Datos del Desafío 3 p. 7 — Condiciones económicas comunes",
            },
            {
                "supuesto": "Utilidad sobre costo directo",
                "valor": 8.0,
                "unidad": "% del costo directo",
                "fuente": "PDF Datos del Desafío 3 p. 7 — Condiciones económicas comunes",
            },
            {
                "supuesto": "IGV sobre subtotal (CD + GG + Utilidad)",
                "valor": 18.0,
                "unidad": "% del subtotal",
                "fuente": "PDF Datos del Desafío 3 p. 7 — Condiciones económicas comunes",
            },
        ],
    )

    # 9) Presupuesto control (29 partidas activas V01)
    escribir_filas(
        wb,
        F.CONTROL,
        [
            {
                "codigo": r["codigo"],
                "descripcion": r["descripcion"],
                "unidad": r["unidad"],
                "metrado": float(r["metrado"]),
                "precio": float(r["precio"]),
                "origen": "Cálculo independiente V01 (09_Datos_del_Proyecto.json)",
            }
            for r in control_rows
        ],
    )

    # 10) Presupuesto preliminar (los 9 registros de 07_Presupuesto_con_Errores.xlsx)
    cat_names = {a.code: a.name for a in apus}
    prelim_rows = []
    for idx, rec in enumerate(audit_records, start=1):
        code = rec.get("codigo")
        eid = rec["id"]
        desc = f"{eid} — {cat_names[code]}" if code and code in cat_names else f"{eid} — Muro exterior ladrillo (sin código)"
        prelim_rows.append({
            "item": code,
            "descripcion": desc,
            "unidad": rec["unidad"],
            "metrado": float(rec["cantidad"]),
            "precio": float(rec["precio"]),
            "notas": f"Parcial declarado: S/ {rec['parcial_declarado']:.2f} (07_Presupuesto_con_Errores.xlsx)",
        })
    escribir_filas(wb, F.PRELIMINAR, prelim_rows)

    wb.save(path)


# --------------------------------------------------------------------------- #
# Main + Verificación integral
# --------------------------------------------------------------------------- #

def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    raw_data = json.loads((RESOURCES / "09_Datos_del_Proyecto.json").read_text(encoding="utf-8"))

    # 1) Catálogo oficial de 34 APUs (apus_desafio3.json)
    apus = build_desafio3_catalog(raw_data["catalogo"])
    catalog_path = OUT / "apus_desafio3.json"
    catalog_path.write_text(
        json.dumps(
            {
                "_origen": "Catálogo oficial Hackathon BIM + IA UNSA 2026 — Desafío 3 (34 partidas EST/ARQ/SAN/ELE).",
                "apus": [a.model_dump(mode="json", exclude_none=True) for a in apus],
            },
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )
    catalog = load_catalog(catalog_path)
    assert len(catalog.apus) == 34, f"Esperado 34 APUs, obtenido {len(catalog.apus)}"

    # 2) Payloads V01 y V02 (v1_desafio3.json y v2_desafio3.json)
    v1_dict = build_sync_payload(raw_data["versiones"]["V01"], "v1", "2026-11-28T09:00:00-05:00")
    v2_dict = build_sync_payload(raw_data["versiones"]["V02"], "v2", "2026-11-28T11:30:00-05:00")
    v1_path = OUT / "v1_desafio3.json"
    v2_path = OUT / "v2_desafio3.json"
    v1_path.write_text(json.dumps(v1_dict, ensure_ascii=False, indent=2), encoding="utf-8")
    v2_path.write_text(json.dumps(v2_dict, ensure_ascii=False, indent=2), encoding="utf-8")

    v1_payload = SyncPayload.model_validate(v1_dict)
    v2_payload = SyncPayload.model_validate(v2_dict)
    assert len(v1_payload.elements) == 520
    assert len(v2_payload.elements) == 520

    # 3) Planos DXF R2010 Nivel 1 y Nivel 2
    dxf_n1 = OUT / "plano_desafio3_n1.dxf"
    dxf_n2 = OUT / "plano_desafio3_n2.dxf"
    write_floor_dxf(dxf_n1, v1_dict, "Nivel 1", "PLANTA NIVEL 1 — Multifamiliar UNSA Desafío 3 (15x24 m)")
    write_floor_dxf(dxf_n2, v1_dict, "Nivel 2", "PLANTA NIVEL 2 — Multifamiliar UNSA Desafío 3 (15x24 m)")

    cad_n1, rep_n1 = read_dxf(dxf_n1, project_id=PROJECT_ID, level="Nivel 1", elevation_m=0.0, height_m=2.8, slab_thickness_m=0.20)
    cad_n2, rep_n2 = read_dxf(dxf_n2, project_id=PROJECT_ID, level="Nivel 2", elevation_m=3.0, height_m=2.8, slab_thickness_m=0.20)
    assert rep_n1.ok and not rep_n1.warnings, f"DXF N1 fallo: {rep_n1}"
    assert rep_n2.ok and not rep_n2.warnings, f"DXF N2 fallo: {rep_n2}"
    slab_n1 = next(e for e in cad_n1.elements if e.category == "Floors")
    slab_n2 = next(e for e in cad_n2.elements if e.category == "Floors")
    assert abs((slab_n1.geometry.area_m2 or 0) - 342.8) < 1e-4, f"Área losa DXF N1={slab_n1.geometry.area_m2}"
    assert abs((slab_n2.geometry.area_m2 or 0) - 342.8) < 1e-4, f"Área losa DXF N2={slab_n2.geometry.area_m2}"

    # 4) Cronograma F1..F4
    crono_path = OUT / "cronograma_desafio3.xlsx"
    write_cronograma_xlsx(crono_path)

    # 5) Presupuesto con errores oficial (copia de 07_Presupuesto_con_Errores.xlsx)
    err_path = OUT / "presupuesto_errores_desafio3.xlsx"
    shutil.copy2(RESOURCES / "07_Presupuesto_con_Errores.xlsx", err_path)
    err_rows = read_budget_rows(err_path)
    assert len(err_rows) == 9, f"Esperado 9 filas de auditoría, obtenido {len(err_rows)}"

    # 6) Presupuesto de control independiente V01
    control_rows = compute_independent_v01_control(raw_data)
    control_path = OUT / "presupuesto_control_desafio3.xlsx"
    totals = write_control_xlsx(control_path, control_rows)
    parsed_control = read_budget_rows(control_path)
    assert len(parsed_control) == len(control_rows)

    # 7) Libro unificado KipuBIM (kipubim_datos_desafio3.xlsx)
    wb_path = OUT / "kipubim_datos_desafio3.xlsx"
    write_team_workbook(wb_path, apus, control_rows, raw_data["auditoria"]["registros"])
    val_rep = validar(wb_path)
    if val_rep.total_errores:
        val_rep.imprimir()
        raise SystemExit(f"kipubim_datos_desafio3.xlsx tiene {val_rep.total_errores} errores")
    team_data, _ = convertir(wb_path)
    assert len(team_data.catalog) == 34

    # 8) Verificación motor determinista + contraste + diff V01→V02 + auditoría
    classifier = PartidaClassifier(catalog)
    engine = CostEngine(catalog, classifier)
    b_v1 = engine.build_budget(v1_payload)
    b_v2 = engine.build_budget(v2_payload)
    assert len(b_v1.unassigned) == 0, f"V1 sin asignar: {b_v1.unassigned[:5]}"
    assert len(b_v2.unassigned) == 0, f"V2 sin asignar: {b_v2.unassigned[:5]}"

    control_classified = classify_rows(parsed_control, classifier)
    contrast = contrast_table(b_v1, control_classified, catalog, tolerance_pct=0.5)
    assert contrast.total_diff_pct == 0.0, f"Diferencia vs control: {contrast.total_diff_pct}%"
    assert all(r.within_tolerance for r in contrast.rows), "Alguna partida fuera de tolerancia vs control"

    diff = budget_diff(v1_payload, b_v1, v2_payload, b_v2, catalog)
    auditor = Auditor(catalog, classifier)
    dups_v1 = auditor.duplicate_elements(v1_payload, b_v1)
    assert len(dups_v1) == 0, f"Duplicados inesperados en V1: {dups_v1}"

    print("=" * 72)
    print(f"Paquete Desafío 3 generado y verificado en: {OUT}")
    print("=" * 72)
    print(f"  1. {v1_path.name}: {len(v1_payload.elements)} elementos | Costo Directo V01 = S/ {b_v1.total_cost_pen:,.2f}")
    print(f"  2. {v2_path.name}: {len(v2_payload.elements)} elementos | Costo Directo V02 (precios V01) = S/ {b_v2.total_cost_pen:,.2f} (delta = S/ {diff.delta_pen:+,.2f}, {diff.delta_pct:+.2f}%)")
    print(f"  3. {dxf_n1.name}: ok={rep_n1.ok}, elements={rep_n1.elements}, layers={rep_n1.layers}")
    print(f"  4. {dxf_n2.name}: ok={rep_n2.ok}, elements={rep_n2.elements}, layers={rep_n2.layers}")
    print(f"  5. {crono_path.name}: 4 fases (F1..F4)")
    print(f"  6. {err_path.name}: {len(err_rows)} registros de auditoría oficiales")
    print(f"  7. {control_path.name}: {len(control_rows)} partidas | CD = S/ {totals['costo_directo']:,.2f} | Total c/IGV = S/ {totals['total_general']:,.2f} | Diff vs KipuBIM = {contrast.total_diff_pct:.2f}%")
    print(f"  8. {catalog_path.name}: {len(catalog.apus)} APUs oficiales validados")
    print(f"  9. {wb_path.name}: validar() = {val_rep.total_errores} errores, {val_rep.total_avisos} avisos | convertir() OK ({len(team_data.scenarios)} escenarios, {len(team_data.seeded_errors)} errores sembrados, {len(team_data.labeled_descriptions)} descripciones)")
    print("-" * 72)
    print("Resumen V01→V02 por partida (delta geométrico + reclasificación, precios base V01):")
    for ch in diff.code_changes:
        print(f"  {ch.code:7s} {ch.name:<32s} {ch.quantity_before:>10,.2f} → {ch.quantity_after:>10,.2f} {ch.unit:<4s} | Δ S/ {ch.delta_pen:>+11,.2f}")


if __name__ == "__main__":
    main()
