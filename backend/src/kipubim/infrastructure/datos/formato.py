"""
Formato único del libro de datos de KipuBIM 5D (kipubim_datos.xlsx).

Es un solo archivo con una pestaña por tema, pensado para subirse a Google
Sheets y que todo el equipo lo edite a la vez. Cada pestaña tiene un dueño.

Este archivo es la fuente de verdad: el generador (generar_plantillas.py) y el
validador (validar.py) leen de aquí. Si cambias una lista o una columna,
cámbiala SOLO aquí y vuelve a generar el libro; así el Excel y el validador
nunca se contradicen.

Cada lista desplegable guarda la etiqueta que ve el equipo (en español) y,
cuando hace falta, el valor interno que usa el contrato JSON
(docs/arq/contrato-datos.md y backend/src/kipubim/models.py). El conversor
Excel → JSON usa esos valores internos.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field

ARCHIVO = "kipubim_datos.xlsx"

# ---------------------------------------------------------------------------
# Disposición de filas (igual en todas las pestañas de datos)
# ---------------------------------------------------------------------------
FILA_ENCABEZADO = 1
FILA_EJEMPLO = 2  # gris, el validador la ignora
PRIMERA_FILA = 3  # aquí empieza a escribir el equipo
ULTIMA_FILA = 400  # hasta dónde llegan listas desplegables y colores

# Acepta códigos del Reglamento Nacional (OE.2.3.2) y del catálogo Desafío 3 (EST-001, ARQ-001, SAN-001, ELE-001).
CODIGO_REGEX = r"^(?:OE(?:\.\d+)+|[A-Z]{2,5}-\d{2,4})$"
TODAS = "TODAS"

HOJA_LEEME = "LEEME"
HOJA_LISTAS = "Listas"

# ---------------------------------------------------------------------------
# Listas desplegables: etiqueta visible -> valor interno del contrato JSON
# ---------------------------------------------------------------------------
UNIDADES = ["m", "m2", "m3", "kg", "und", "glb", "pto"]

BASES = {
    "volumen (m3)": "volume_m3",
    "área de una cara (m2)": "area_m2",
    "área lateral (m2)": "lateral_area_m2",
    "longitud (m)": "length_m",
    "por elemento (und)": "1",
}
UNIDAD_DE_BASE = {
    "volumen (m3)": "m3",
    "área de una cara (m2)": "m2",
    "área lateral (m2)": "m2",
    "longitud (m)": "m",
    "por elemento (und)": "und",
}

CONDICIONES = {
    "Siempre": None,
    "Solo si el acero no está modelado": "if_rebar_not_modeled",
}

# Valor interno = `category` del payload de sincronización (el parser DXF mapea
# sus capas a estas mismas categorías). Coincide con applies_to.categories.
CATEGORIAS_REVIT = {
    "Muros": "Walls",
    "Pilares estructurales": "Structural Columns",
    "Suelos / losas": "Floors",
    "Vigas (armazón estructural)": "Structural Framing",
    "Cimentación estructural": "Structural Foundations",
    "Puertas": "Doors",
    "Ventanas": "Windows",
}
CAPAS_DXF = ["MUROS", "COLUMNAS", "LOSAS"]

TIPOS_ERROR = {
    "Duplicidad": "duplicate",
    "Desfase 2D/3D": "mismatch_2d_3d",
    "Partida fantasma": "ghost_item",
    "Familia o capa mal nombrada": "misclassified",
}
DONDE = ["Modelo Revit", "Plano DXF", "Presupuesto Excel"]
VERSIONES = ["v1", "v2"]

TIPOS_ESCENARIO = {
    "Variación de precio": "price_change",
    "Alternativa constructiva": "alternative",
}
COMPONENTES = {
    "Precio unitario completo": "unit_price",
    "Mano de obra": "mano_obra_pen",
    "Materiales": "materiales_pen",
    "Equipos": "equipos_pen",
}

LISTAS: dict[str, list[str]] = {
    "unidades": UNIDADES,
    "bases": list(BASES),
    "condiciones": list(CONDICIONES),
    "categorias_revit": list(CATEGORIAS_REVIT),
    "capas_dxf": CAPAS_DXF,
    "tipos_error": list(TIPOS_ERROR),
    "donde": DONDE,
    "versiones": VERSIONES,
    "tipos_escenario": list(TIPOS_ESCENARIO),
    "componentes": list(COMPONENTES),
}

# Rango que alimenta las listas desplegables de códigos: la columna Código de
# APUs, leída en vivo. Si Christian agrega una partida, aparece en todas.
RANGO_CODIGOS = f"APUs!$A${PRIMERA_FILA}:$A${ULTIMA_FILA}"

FMT_SOLES = "#,##0.00"
FMT_DECIMAL = "#,##0.00"
FMT_PCT = "0.0"

# ---------------------------------------------------------------------------
# Estructuras
# ---------------------------------------------------------------------------
Letra = Callable[[str], str]  # clave de columna -> letra de Excel


@dataclass(frozen=True)
class Columna:
    encabezado: str
    clave: str
    ayuda: str
    # texto | numero | lista | codigo (referencia al catálogo) | formula
    tipo: str = "texto"
    lista: str | None = None
    obligatoria: bool = False
    unica: bool = False
    formato_codigo: bool = False  # debe verse como OE.x.x
    permite_todas: bool = False  # código que además acepta TODAS
    minimo: float | None = None
    maximo: float | None = None
    formato: str | None = None
    ancho: int = 18
    formula: Callable[[int, Letra], str] | None = None

    @property
    def titulo(self) -> str:
        """Texto exacto del encabezado en Excel (con * si es obligatoria)."""
        return f"{self.encabezado} *" if self.obligatoria else self.encabezado


@dataclass(frozen=True, eq=False)  # se compara por identidad (y sirve de clave de dict)
class Hoja:
    nombre: str
    dueno: str
    descripcion: str
    columnas: list[Columna]
    ejemplo: dict[str, object] = field(default_factory=dict)

    def letra(self, clave: str) -> str:
        from openpyxl.utils import get_column_letter

        for i, c in enumerate(self.columnas, start=1):
            if c.clave == clave:
                return get_column_letter(i)
        raise KeyError(clave)

    def col(self, clave: str) -> Columna:
        return next(c for c in self.columnas if c.clave == clave)


@dataclass(frozen=True)
class Seccion:
    """Parte del LEEME dirigida a una persona."""

    persona: str
    pasos: list[str]


# ---------------------------------------------------------------------------
# Christian — catálogo de APUs
# ---------------------------------------------------------------------------
CHRISTIAN = "Christian"

APUS = Hoja(
    nombre="APUs",
    dueno=CHRISTIAN,
    descripcion="Una fila por partida, con su precio desglosado. Las partidas fantasma "
    "(encofrado, acero, tarrajeo…) también van aquí con su precio. La columna Código "
    "alimenta las listas desplegables de todas las demás pestañas.",
    columnas=[
        Columna("Código", "codigo", "Código de la partida según el Reglamento Nacional de "
                "Metrados, formato OE.x.x.x (ej. OE.2.3.7.1). Es la llave que usan todos: "
                "no lo cambies después de que otros lo usen.",
                obligatoria=True, unica=True, formato_codigo=True, ancho=14),
        Columna("Nombre de la partida", "nombre", "Nombre completo, como en S10.",
                obligatoria=True, ancho=44),
        Columna("Unidad", "unidad", "Unidad de medida de la partida.", tipo="lista",
                lista="unidades", obligatoria=True, ancho=9),
        Columna("Precio unitario (S/)", "precio_unitario", "Se calcula solo: mano de obra + "
                "materiales + equipos. No escribas aquí.", tipo="formula",
                formato=FMT_SOLES, ancho=14,
                formula=lambda f, c: (
                    f'=IF(COUNT({c("mano_obra")}{f}:{c("equipos")}{f})=0,"",'
                    f'SUM({c("mano_obra")}{f}:{c("equipos")}{f}))')),
        Columna("Mano de obra (S/)", "mano_obra", "Costo de mano de obra por unidad.",
                tipo="numero", obligatoria=True, minimo=0, formato=FMT_SOLES, ancho=13),
        Columna("Materiales (S/)", "materiales", "Costo de materiales por unidad.",
                tipo="numero", obligatoria=True, minimo=0, formato=FMT_SOLES, ancho=13),
        Columna("Equipos (S/)", "equipos", "Costo de equipos y herramientas por unidad. "
                "Si no tiene, escribe 0.",
                tipo="numero", obligatoria=True, minimo=0, formato=FMT_SOLES, ancho=13),
        Columna("Merma (%)", "merma", "Escribe 5 para 5 %. Si no aplica, 0.",
                tipo="numero", obligatoria=True, minimo=0, maximo=100, formato=FMT_PCT,
                ancho=10),
        Columna("Horas-hombre por unidad", "hh", "HH por unidad de partida (sale del "
                "rendimiento de la cuadrilla).", tipo="numero", obligatoria=True,
                minimo=0, formato=FMT_DECIMAL, ancho=13),
        Columna("Fuente del precio", "fuente", "De dónde sale el precio (CAPECO, cotización, "
                "revista Costos…). El jurado pide fuentes explícitas.",
                obligatoria=True, ancho=34),
        Columna("Fecha del precio", "fecha", "Mes y año, ej. nov-2026.", ancho=13),
        Columna("Referencia normativa", "norma", "Capítulo de la norma de metrados que "
                "respalda la partida. Se cita en cada alerta.", ancho=34),
        Columna("Otros nombres (alias)", "alias", "Cómo suele aparecer esta partida en "
                "presupuestos de otros, separados por punto y coma. Ej.: excav. zanjas; "
                "excavación de cimentación. Ayuda a la IA a reconocerla.", ancho=40),
    ],
    ejemplo={
        "codigo": "OE.2.3.7.1", "nombre": "Concreto en columnas f'c=210 kg/cm2",
        "unidad": "m3", "mano_obra": 112.40, "materiales": 338.20, "equipos": 35.00,
        "merma": 5, "hh": 4.2, "fuente": "EJEMPLO — CAPECO / precios Arequipa",
        "fecha": "nov-2026", "norma": "EJEMPLO — Norma de metrados, concreto armado",
        "alias": "concreto columnas fc 210; c°a° columnas",
    },
)

FANTASMAS = Hoja(
    nombre="Fantasmas",
    dueno=CHRISTIAN,
    descripcion="Qué partidas no modeladas en 3D se deducen de cada partida principal, "
    "y con qué medida se calculan.",
    columnas=[
        Columna("Partida principal (código)", "padre", "La partida que SÍ se modela en 3D "
                "(ej. concreto en columnas).", tipo="codigo", obligatoria=True, ancho=16),
        Columna("Partida fantasma (código)", "fantasma", "La partida que depende de la "
                "principal pero no se modela (encofrado, acero, tarrajeo, curado…). "
                "También necesita su fila con precio en la pestaña APUs.",
                tipo="codigo", obligatoria=True, ancho=16),
        Columna("Se calcula a partir de", "base", "Qué medida del elemento 3D se usa. "
                "Área de una cara: muro = largo × alto; losa = área en planta. "
                "Área lateral: muro = ambas caras; columna = perímetro × altura.",
                tipo="lista", lista="bases", obligatoria=True, ancho=22),
        Columna("Factor", "factor", "Por cuánto se multiplica la medida. Ej.: acero = "
                "volumen × 120 kg/m3, entonces 120. Si es la misma medida, 1.",
                tipo="numero", obligatoria=True, minimo=0, formato=FMT_DECIMAL, ancho=9),
        Columna("Condición", "condicion", "Cuándo aplica. Si lo dejas vacío se toma 'Siempre'.",
                tipo="lista", lista="condiciones", ancho=30),
        Columna("Justificación o norma", "justificacion", "Por qué existe esta partida y de "
                "dónde sale el factor (norma, cuantía típica, experiencia).", ancho=48),
    ],
    ejemplo={
        "padre": "OE.2.3.7.1", "fantasma": "OE.2.3.7.3", "base": "volumen (m3)",
        "factor": 120, "condicion": "Solo si el acero no está modelado",
        "justificacion": "EJEMPLO — cuantía supuesta 120 kg/m3; indicar fuente",
    },
)

MAPEO = Hoja(
    nombre="Mapeo",
    dueno=CHRISTIAN,
    descripcion="Qué partida principal se cobra por cada tipo de elemento. Sirve igual "
    "para el modelo Revit y para el plano DXF (la capa MUROS se lee como Muros, etc.).",
    columnas=[
        Columna("Categoría en Revit", "categoria", "Categoría del elemento.", tipo="lista",
                lista="categorias_revit", obligatoria=True, ancho=24),
        Columna("Si el material contiene", "filtro", "Opcional. Texto que debe aparecer en "
                "el material para usar esta fila (ej. '210' o 'King Kong'). Sirve cuando una "
                "misma categoría tiene varias partidas. Varios textos: sepáralos con punto "
                "y coma.", ancho=22),
        Columna("Partida principal (código)", "partida", "Partida que se cobra por este "
                "elemento.", tipo="codigo", obligatoria=True, ancho=16),
        Columna("Se mide por", "base", "Con qué medida del elemento se calcula el metrado.",
                tipo="lista", lista="bases", obligatoria=True, ancho=22),
        Columna("Factor", "factor", "Casi siempre vacío (= 1). Úsalo cuando el metrado no es "
                "la medida tal cual. Ej.: concreto de losa aligerada h=20 = área × 0.0875 "
                "m3/m2, entonces 0.0875.", tipo="numero", minimo=0, formato="0.0000", ancho=9),
        Columna("Notas", "notas", "Opcional.", ancho=36),
    ],
    ejemplo={
        "categoria": "Pilares estructurales", "filtro": "210", "partida": "OE.2.3.7.1",
        "base": "volumen (m3)", "notas": "EJEMPLO — columnas de concreto f'c=210",
    },
)

DESCRIPCIONES = Hoja(
    nombre="Descripciones reales",
    dueno=CHRISTIAN,
    descripcion="Cómo aparecen las partidas en presupuestos reales (con abreviaturas y "
    "errores incluidos) y qué código les corresponde. Con esto se mide qué tan bien "
    "acierta la IA; sin datos reales, su % de confianza no se puede defender ante el jurado.",
    columnas=[
        Columna("Descripción tal como aparece", "descripcion", "Cópiala tal cual de un "
                "presupuesto real: mayúsculas, abreviaturas y faltas incluidas.",
                obligatoria=True, ancho=50),
        Columna("Unidad tal como aparece", "unidad", "También tal cual (M3, m³, ml…).",
                ancho=14),
        Columna("Código correcto", "codigo", "La partida del catálogo que le corresponde.",
                tipo="codigo", obligatoria=True, ancho=16),
    ],
    ejemplo={
        "descripcion": "EXCAV. MANUAL TERRENO NORMAL ZAPATAS", "unidad": "M3",
        "codigo": "OE.2.1.1",
    },
)

# ---------------------------------------------------------------------------
# Erick (con María) — errores sembrados
# ---------------------------------------------------------------------------
ERRORES = Hoja(
    nombre="Errores sembrados",
    dueno="Erick (con María)",
    descripcion="Cada error puesto a propósito en el modelo, el plano o el Excel, y qué "
    "debería detectar el sistema. Es el examen con sus respuestas: cada fila se "
    "vuelve una prueba automática.",
    columnas=[
        Columna("ID", "id", "Identificador corto: ERR-01, ERR-02…", obligatoria=True,
                unica=True, ancho=9),
        Columna("Versión", "version", "En qué versión del edificio está el error.",
                tipo="lista", lista="versiones", obligatoria=True, ancho=9),
        Columna("Tipo de error", "tipo", "Qué alerta debería dispararse.", tipo="lista",
                lista="tipos_error", obligatoria=True, ancho=24),
        Columna("Dónde está el error", "donde", "En qué archivo se sembró.", tipo="lista",
                lista="donde", obligatoria=True, ancho=18),
        Columna("ElementId (Revit)", "element_id", "Número de ID del elemento en Revit "
                "(Gestionar → ID de la selección). Obligatorio si el error está en el modelo.",
                ancho=13),
        Columna("Capa DXF", "capa", "Obligatoria si el error está en el plano.", tipo="lista",
                lista="capas_dxf", ancho=12),
        Columna("Partida relacionada (código)", "partida", "Código del catálogo, si aplica.",
                tipo="codigo", ancho=16),
        Columna("Qué se hizo mal a propósito", "descripcion", "Describe el error tal como "
                "lo sembraste.", obligatoria=True, ancho=40),
        Columna("Qué debe detectar el sistema", "esperado", "La alerta que esperas ver, "
                "con su número (m2, m3…).", obligatoria=True, ancho=40),
        Columna("Impacto esperado (S/)", "impacto", "Cuánto dinero debería mostrar la "
                "alerta. Si aún no lo sabes, déjalo vacío y complétalo con Christian.",
                tipo="numero", minimo=0, formato=FMT_SOLES, ancho=14),
        Columna("Cómo se calculó el impacto", "calculo", "Cuenta corta: metrado × precio.",
                ancho=34),
    ],
    ejemplo={
        "id": "ERR-01", "version": "v1", "tipo": "Partida fantasma",
        "donde": "Presupuesto Excel", "element_id": 8492, "partida": "OE.3.2.1",
        "descripcion": "EJEMPLO — el Excel preliminar no incluye el tarrajeo del muro 8492",
        "esperado": "Alerta de partida fantasma: tarrajeo en ambas caras (34.72 m2)",
        "impacto": 1450, "calculo": "34.72 m2 × P.U. de tarrajeo del catálogo",
    },
)

# ---------------------------------------------------------------------------
# Gabriela — escenarios
# ---------------------------------------------------------------------------
GABRIELA = "Gabriela"

ESCENARIOS = Hoja(
    nombre="Escenarios",
    dueno=GABRIELA,
    descripcion="Qué pasa con el costo si cambia el precio de un insumo o si se usa "
    "otra solución constructiva.",
    columnas=[
        Columna("ID", "id", "Identificador corto: ESC-01, ESC-02…", obligatoria=True,
                unica=True, ancho=9),
        Columna("Nombre del escenario", "nombre", "Nombre corto para la pantalla.",
                obligatoria=True, ancho=28),
        Columna("Tipo", "tipo", "Variación de precio o alternativa constructiva.",
                tipo="lista", lista="tipos_escenario", obligatoria=True, ancho=22),
        Columna("Partida afectada (código)", "partida", "Código del catálogo, o TODAS "
                "(primera opción de la lista).", tipo="codigo", permite_todas=True,
                obligatoria=True, ancho=16),
        Columna("Qué parte del precio cambia", "componente", "Solo para 'Variación de precio'.",
                tipo="lista", lista="componentes", ancho=22),
        Columna("Variación (%)", "variacion", "+15 si sube 15 %, -10 si baja 10 %. Solo para "
                "'Variación de precio'.", tipo="numero", minimo=-100, maximo=500,
                formato=FMT_PCT, ancho=11),
        Columna("Partida alternativa (código)", "alternativa", "Solo para 'Alternativa "
                "constructiva': la partida que reemplaza a la afectada. Debe existir en "
                "APUs con su precio.", tipo="codigo", ancho=16),
        Columna("Supuesto", "supuesto", "Por qué este escenario es razonable.",
                obligatoria=True, ancho=40),
        Columna("Fuente", "fuente", "De dónde sale la cifra (INEI, cotización, boletín…).",
                obligatoria=True, ancho=30),
    ],
    ejemplo={
        "id": "ESC-01", "nombre": "Alza del acero", "tipo": "Variación de precio",
        "partida": "OE.2.3.7.3", "componente": "Materiales", "variacion": 15,
        "supuesto": "EJEMPLO — el acero sube 15 % en el periodo de obra",
        "fuente": "EJEMPLO — indicar boletín o cotización",
    },
)

KPIS = Hoja(
    nombre="KPIs",
    dueno=GABRIELA,
    descripcion="Indicadores que mostrará el dashboard.",
    columnas=[
        Columna("KPI", "kpi", "Nombre corto del indicador.", obligatoria=True, ancho=28),
        Columna("Qué mide", "que_mide", "Una frase.", obligatoria=True, ancho=36),
        Columna("Cómo se calcula (en palabras)", "calculo", "La fórmula explicada, sin "
                "símbolos raros.", obligatoria=True, ancho=44),
        Columna("Unidad", "unidad", "S/, %, horas…", ancho=10),
        Columna("Fuente o supuesto", "fuente", "De dónde sale cada dato.", obligatoria=True,
                ancho=32),
    ],
    ejemplo={
        "kpi": "Tiempo de revisión de metrados", "que_mide": "Horas que toma auditar "
        "el presupuesto", "calculo": "Horas de revisión manual menos horas con KipuBIM",
        "unidad": "horas", "fuente": "EJEMPLO — medición del equipo en el caso de prueba",
    },
)

NO_BIM = Hoja(
    nombre="Costo de no usar BIM",
    dueno=GABRIELA,
    descripcion="Supuestos para estimar el ahorro frente a corregir errores como adendas "
    "en obra.",
    columnas=[
        Columna("Supuesto", "supuesto", "Qué se supone.", obligatoria=True, ancho=44),
        Columna("Valor", "valor", "Solo el número.", tipo="numero", obligatoria=True,
                formato=FMT_DECIMAL, ancho=12),
        Columna("Unidad", "unidad", "Ej.: S/ por adenda, %, días.", obligatoria=True, ancho=16),
        Columna("Fuente", "fuente", "De dónde sale.", obligatoria=True, ancho=36),
    ],
    ejemplo={
        "supuesto": "Recargo por corregir un error de metrado en obra",
        "valor": 1.5, "unidad": "veces el costo original",
        "fuente": "EJEMPLO — reemplazar por un dato con fuente",
    },
)

# ---------------------------------------------------------------------------
# Presupuestos (control y preliminar): mismas columnas
# ---------------------------------------------------------------------------
def _columnas_presupuesto() -> list[Columna]:
    return [
        Columna("Código de partida", "codigo", "Código del catálogo (pestaña APUs).",
                tipo="codigo", obligatoria=True, ancho=16),
        Columna("Descripción", "descripcion", "Nombre de la partida.", obligatoria=True,
                ancho=42),
        Columna("Unidad", "unidad", "Debe ser la misma unidad del catálogo.", tipo="lista",
                lista="unidades", obligatoria=True, ancho=9),
        Columna("Metrado", "metrado", "Cantidad total de la partida. (En la fila de ejemplo "
                "va vacío a propósito, para que el sistema no la cuente.)", tipo="numero",
                obligatoria=True, minimo=0, formato=FMT_DECIMAL, ancho=12),
        Columna("Precio unitario (S/)", "precio", "Precio por unidad.", tipo="numero",
                obligatoria=True, minimo=0, formato=FMT_SOLES, ancho=14),
        Columna("Parcial (S/)", "parcial", "Se calcula solo: metrado × precio unitario.",
                tipo="formula", formato=FMT_SOLES, ancho=14,
                formula=lambda f, c: (
                    f'=IF(OR({c("metrado")}{f}="",{c("precio")}{f}=""),"",'
                    f'{c("metrado")}{f}*{c("precio")}{f})')),
        Columna("Elementos o capa de origen", "origen", "Opcional: de dónde sale el metrado "
                "(ej. 'Columnas Nivel 1', 'capa MUROS').", ancho=28),
        Columna("Notas", "notas", "Opcional.", ancho=30),
    ]


EJEMPLO_PRESUPUESTO = {
    "codigo": "OE.2.3.7.1", "descripcion": "EJEMPLO — Concreto en columnas f'c=210 kg/cm2",
    "unidad": "m3", "precio": 485.60, "origen": "Columnas Nivel 1 y 2",
}

# Los nombres de estas dos pestañas los busca el backend (kipubim/excel.py).
CONTROL = Hoja(
    nombre="Presupuesto control",
    dueno=CHRISTIAN,
    descripcion="Presupuesto hecho a mano (S10/Excel) del edificio de prueba v1. Es la "
    "tabla de contraste que piden las bases: si KipuBIM da el mismo total, el cálculo "
    "queda verificado.",
    columnas=_columnas_presupuesto(),
    ejemplo=EJEMPLO_PRESUPUESTO,
)
def _parcial() -> Columna:
    return Columna("Parcial (S/)", "parcial", "Se calcula solo: metrado × precio unitario.",
                   tipo="formula", formato=FMT_SOLES, ancho=14,
                   formula=lambda f, c: (
                       f'=IF(OR({c("metrado")}{f}="",{c("precio")}{f}=""),"",'
                       f'{c("metrado")}{f}*{c("precio")}{f})'))


# El preliminar imita el Excel de un proyectista: texto libre, abreviaturas y unidades
# como vengan. Por eso NO usa listas desplegables: la IA es la que debe reconocer cada
# línea (y el ingeniero confirmar las dudosas).
PRELIMINAR = Hoja(
    nombre="Presupuesto preliminar",
    dueno="por definir",
    descripcion="Presupuesto preliminar tal como lo haría un proyectista (texto libre), con "
    "omisiones controladas (las de la pestaña Errores sembrados). Es lo que el sistema "
    "audita en la demo.",
    columnas=[
        Columna("Ítem", "item", "Numeración propia del presupuesto (01.02, 03.01…). Opcional.",
                ancho=10),
        Columna("Descripción", "descripcion", "Tal como la escribiría el proyectista: "
                "abreviaturas incluidas (ej. «Conc. col. f'c 210»).", obligatoria=True,
                ancho=46),
        Columna("Unidad", "unidad", "Tal como venga (m3, M3, m²…).", ancho=9),
        Columna("Metrado", "metrado", "Cantidad total. (En la fila de ejemplo va vacío a "
                "propósito, para que el sistema no la cuente.)", tipo="numero",
                obligatoria=True, minimo=0, formato=FMT_DECIMAL, ancho=12),
        Columna("Precio unitario (S/)", "precio", "Precio por unidad.", tipo="numero",
                minimo=0, formato=FMT_SOLES, ancho=14),
        _parcial(),
        Columna("Notas", "notas", "Opcional (ej. «omitido a propósito: ERR-03»).", ancho=34),
    ],
    ejemplo={"item": "02.05", "descripcion": "EJEMPLO — Conc. col. f'c 210", "unidad": "M3",
             "precio": 485.60},
)

# ---------------------------------------------------------------------------
# Libro completo
# ---------------------------------------------------------------------------
HOJAS = [APUS, FANTASMAS, MAPEO, DESCRIPCIONES, ERRORES, ESCENARIOS, KPIS, NO_BIM,
         CONTROL, PRELIMINAR]

SECCIONES = [
    Seccion(CHRISTIAN, [
        "APUs: primero solo las partidas que usa el edificio de prueba (10–15). Hazlo "
        "antes que nada: las demás pestañas eligen sus códigos de esta columna.",
        "Fantasmas: qué partidas se deducen de cada partida principal.",
        "Mapeo: qué partida le toca a cada categoría de elemento.",
        "Descripciones reales: 40–60 líneas copiadas de presupuestos reales de Arequipa.",
        "Presupuesto control: tu presupuesto a mano del edificio v1.",
    ]),
    Seccion("Erick (con María)", [
        "Errores sembrados: 3 a 5 errores, uno por fila. Pide a María los ElementId y "
        "completa el impacto en S/ con Christian.",
    ]),
    Seccion(GABRIELA, [
        "Escenarios: 3 o 4 bastan para la demo.",
        "KPIs y Costo de no usar BIM: cada cifra con su fuente.",
        "Si propones una alternativa constructiva, pide a Christian que agregue su APU.",
    ]),
    Seccion("Por definir", [
        "Presupuesto preliminar: el Excel con omisiones controladas que el sistema audita.",
    ]),
    Seccion("Rodrigo", [
        "Archivo → Descargar → Microsoft Excel (.xlsx) y correr tools/validar.py sobre el "
        "archivo descargado. Reenviar a cada uno sus mensajes.",
    ]),
]
