"""
Genera el libro de datos vacío (kipubim_datos.xlsx) a partir de formato.py.

Uso (desde backend/):
    uv run kipubim-plantilla [carpeta]

Por defecto escribe en datos/plantillas/. El archivo se sube una sola vez a Google
Sheets y desde ahí lo edita todo el equipo. Vuelve a generarlo solo si cambias
formato.py ANTES de subirlo; después, los cambios de estructura se hacen a mano
en Sheets (y también en formato.py, para que el validador siga coincidiendo).

No lleva bloqueo de hojas: Google Sheets no lo respeta igual que Excel. Las
protecciones se configuran en Sheets (ver docs/equipo/README.md).
"""

from __future__ import annotations

import sys
from pathlib import Path

from openpyxl import Workbook
from openpyxl.comments import Comment
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.datavalidation import DataValidation

from . import PLANTILLAS
from . import formato as F

FUENTE = "Arial"
COLOR_ENCABEZADO = "1F4E5F"
COLOR_EJEMPLO = "EDEDED"
COLOR_LLENAR = "FFF6CC"
COLOR_CALCULADO = "DDEBF7"

# Color de pestaña según el dueño: así cada uno reconoce las suyas.
COLOR_DUENO = {
    F.CHRISTIAN: "2F80ED",
    "Erick (con María)": "27AE60",
    F.GABRIELA: "F2994A",
}
COLOR_SIN_DUENO = "9B9B9B"

BORDE = Border(bottom=Side(style="thin", color="BFBFBF"))

LEYENDA = [
    (COLOR_LLENAR, "Amarillo: aquí escribes tú."),
    (COLOR_CALCULADO, "Azul: se calcula solo, no escribas."),
    (COLOR_EJEMPLO, "Gris (fila 2): ejemplo de cómo llenar. El validador la ignora; "
                    "puedes dejarla."),
]

REGLAS = [
    "Edita solo tus pestañas: el color de la pestaña indica de quién es (ver tabla abajo).",
    "No cambies, muevas ni agregues columnas, ni renombres pestañas: el sistema las busca "
    "por su nombre exacto.",
    "Empieza a escribir en la fila 3. La fila 2 (gris) es solo un ejemplo.",
    "Usa las listas desplegables. Si la hoja no te deja escribir algo, es para evitar un error.",
    "Los códigos de partida se eligen de la lista: salen en vivo de la pestaña APUs.",
    "Escribe los números sin «S/», sin «%» y sin espacios.",
    "Las columnas con * son obligatorias.",
    "Si algo se rompe, no pasa nada: Archivo → Historial de versiones permite volver atrás.",
]

LISTA_CODIGOS_CON_TODAS = "codigos_con_todas"


def fuente(**kw) -> Font:
    return Font(name=FUENTE, size=kw.pop("size", 10), **kw)


def relleno(color: str) -> PatternFill:
    return PatternFill("solid", start_color=color, end_color=color)


# ---------------------------------------------------------------------------
# Pestaña oculta con las listas desplegables
# ---------------------------------------------------------------------------
def crear_listas(wb: Workbook) -> dict[str, str]:
    ws = wb.create_sheet(F.HOJA_LISTAS)
    rangos: dict[str, str] = {}
    for i, (nombre, valores) in enumerate(F.LISTAS.items(), start=1):
        letra = get_column_letter(i)
        ws.cell(row=1, column=i, value=nombre).font = fuente(bold=True)
        for j, v in enumerate(valores, start=2):
            ws.cell(row=j, column=i, value=v).font = fuente()
        rangos[nombre] = f"{F.HOJA_LISTAS}!${letra}$2:${letra}${len(valores) + 1}"
        ws.column_dimensions[letra].width = 30

    # Códigos de APUs + "TODAS" (para Escenarios). Cada fila refleja en vivo la
    # misma fila de APUs, así que nunca hay que copiar códigos a mano.
    i = len(F.LISTAS) + 1
    letra = get_column_letter(i)
    ws.cell(row=1, column=i, value=LISTA_CODIGOS_CON_TODAS).font = fuente(bold=True)
    ws.cell(row=2, column=i, value=F.TODAS)
    for f in range(F.PRIMERA_FILA, F.ULTIMA_FILA + 1):
        ws.cell(row=f, column=i, value=f'=IF(APUs!A{f}="","",APUs!A{f})')
    rangos[LISTA_CODIGOS_CON_TODAS] = f"{F.HOJA_LISTAS}!${letra}$2:${letra}${F.ULTIMA_FILA}"

    ws.sheet_state = "hidden"
    return rangos


def validacion_lista(rango: str, mensaje: str) -> DataValidation:
    return DataValidation(
        type="list", formula1=f"={rango}", allow_blank=True,
        showErrorMessage=True, errorStyle="stop",
        errorTitle="Valor no válido", error=mensaje,
    )


def validacion_de(col: F.Columna, rangos: dict[str, str]) -> DataValidation:
    if col.tipo == "lista":
        dv = validacion_lista(rangos[col.lista], "Elige un valor de la lista desplegable.")
    elif col.tipo == "codigo":
        rango = rangos[LISTA_CODIGOS_CON_TODAS] if col.permite_todas else F.RANGO_CODIGOS
        dv = validacion_lista(rango, "Ese código no está en la pestaña APUs. Elige uno de "
                              "la lista o pide a Christian que lo agregue.")
    elif col.tipo == "numero":
        mn = col.minimo if col.minimo is not None else -1e12
        mx = col.maximo if col.maximo is not None else 1e12
        dv = DataValidation(
            type="decimal", operator="between", formula1=str(mn), formula2=str(mx),
            allow_blank=True, showErrorMessage=True, errorStyle="stop",
            errorTitle="Solo números",
            error=(f"Escribe solo un número entre {mn:g} y {mx:g}, sin «S/», «%» ni espacios."
                   if col.minimo is not None or col.maximo is not None
                   else "Escribe solo un número, sin «S/», «%» ni espacios."),
        )
    else:
        dv = DataValidation(allow_blank=True)
    dv.showInputMessage = True
    dv.promptTitle = col.encabezado[:32]
    dv.prompt = col.ayuda[:250]
    return dv


# ---------------------------------------------------------------------------
# Pestañas de datos
# ---------------------------------------------------------------------------
def crear_hoja_datos(wb: Workbook, hoja: F.Hoja, rangos: dict[str, str]) -> None:
    ws = wb.create_sheet(hoja.nombre)
    ws.sheet_properties.tabColor = COLOR_DUENO.get(hoja.dueno, COLOR_SIN_DUENO)

    for i, col in enumerate(hoja.columnas, start=1):
        letra = get_column_letter(i)
        ws.column_dimensions[letra].width = col.ancho

        enc = ws.cell(row=F.FILA_ENCABEZADO, column=i, value=col.titulo)
        enc.font = fuente(bold=True, color="FFFFFF")
        enc.fill = relleno(COLOR_ENCABEZADO)
        enc.alignment = Alignment(wrap_text=True, vertical="center", horizontal="center")
        enc.comment = Comment(col.ayuda, "KipuBIM", width=320, height=110)

        ej = ws.cell(row=F.FILA_EJEMPLO, column=i)
        if col.tipo == "formula":
            ej.value = col.formula(F.FILA_EJEMPLO, hoja.letra)
        else:
            ej.value = hoja.ejemplo.get(col.clave)
        ej.font = fuente(italic=True, color="7F7F7F")
        ej.fill = relleno(COLOR_EJEMPLO)
        if col.formato:
            ej.number_format = col.formato

        color = COLOR_CALCULADO if col.tipo == "formula" else COLOR_LLENAR
        for f in range(F.PRIMERA_FILA, F.ULTIMA_FILA + 1):
            c = ws.cell(row=f, column=i)
            c.fill = relleno(color)
            c.font = fuente()
            c.border = BORDE
            if col.formato:
                c.number_format = col.formato
            if col.tipo == "formula":
                c.value = col.formula(f, hoja.letra)

        if col.tipo != "formula":
            dv = validacion_de(col, rangos)
            ws.add_data_validation(dv)
            dv.add(f"{letra}{F.PRIMERA_FILA}:{letra}{F.ULTIMA_FILA}")

    ws.row_dimensions[F.FILA_ENCABEZADO].height = 42
    ws["A2"].comment = Comment(f"Fila de ejemplo (gris). El validador la ignora. "
                               f"Responsable de esta pestaña: {hoja.dueno}.", "KipuBIM")
    ws.freeze_panes = f"A{F.PRIMERA_FILA}"


# ---------------------------------------------------------------------------
# LEEME
# ---------------------------------------------------------------------------
def crear_leeme(wb: Workbook) -> None:
    ws = wb.create_sheet(F.HOJA_LEEME, 0)
    ws.sheet_properties.tabColor = COLOR_ENCABEZADO
    ws.sheet_view.showGridLines = False
    ws.column_dimensions["A"].width = 30
    ws.column_dimensions["B"].width = 20
    ws.column_dimensions["C"].width = 95
    envolver = Alignment(wrap_text=True, vertical="top")
    fila = 1

    def escribir(texto: str, *, col: int = 1, unir: bool = True, **estilo) -> None:
        nonlocal fila
        if unir and col == 1:
            ws.merge_cells(start_row=fila, start_column=1, end_row=fila, end_column=3)
        c = ws.cell(row=fila, column=col, value=texto)
        c.font = fuente(**estilo)
        c.alignment = envolver
        fila += 1

    def titulo(texto: str) -> None:
        nonlocal fila
        fila += 1
        escribir(texto, bold=True, size=12, color=COLOR_ENCABEZADO)

    def encabezado_tabla(textos: list[str]) -> None:
        nonlocal fila
        for i, t in enumerate(textos, start=1):
            c = ws.cell(row=fila, column=i, value=t)
            c.font = fuente(bold=True, color="FFFFFF")
            c.fill = relleno(COLOR_ENCABEZADO)
        fila += 1

    escribir("KipuBIM 5D — Datos del proyecto", bold=True, size=16, color=COLOR_ENCABEZADO)
    escribir("Un solo archivo para todo el equipo. Cada pestaña tiene un dueño; el sistema "
             "lee todas las pestañas y calcula con estos datos. La IA nunca inventa un precio: "
             "todos salen de aquí.", italic=True)

    titulo("Quién llena qué")
    encabezado_tabla(["Pestaña", "Responsable", "Para qué sirve"])
    for hoja in F.HOJAS:
        a = ws.cell(row=fila, column=1, value=hoja.nombre)
        a.font = fuente(bold=True, color="FFFFFF")
        a.fill = relleno(COLOR_DUENO.get(hoja.dueno, COLOR_SIN_DUENO))
        ws.cell(row=fila, column=2, value=hoja.dueno).font = fuente()
        c = ws.cell(row=fila, column=3, value=hoja.descripcion)
        c.font, c.alignment = fuente(), envolver
        fila += 1

    titulo("Colores de las celdas")
    for color, texto in LEYENDA:
        ws.cell(row=fila, column=1).fill = relleno(color)
        ws.merge_cells(start_row=fila, start_column=2, end_row=fila, end_column=3)
        escribir(texto, col=2)

    titulo("Reglas de oro")
    for regla in REGLAS:
        escribir(f"• {regla}")

    titulo("Pasos por persona")
    for seccion in F.SECCIONES:
        escribir(seccion.persona, bold=True)
        for i, paso in enumerate(seccion.pasos, start=1):
            escribir(f"   {i}. {paso}")

    titulo("Qué va en cada columna")
    for hoja in F.HOJAS:
        fila += 1
        escribir(f"Pestaña «{hoja.nombre}»", bold=True)
        encabezado_tabla(["Columna", "¿Obligatoria?", "Qué poner"])
        for col in hoja.columnas:
            obligatoria = "calculada" if col.tipo == "formula" else (
                "sí" if col.obligatoria else "no")
            ws.cell(row=fila, column=1, value=col.encabezado).font = fuente(bold=True)
            ws.cell(row=fila, column=2, value=obligatoria).font = fuente()
            c = ws.cell(row=fila, column=3, value=col.ayuda)
            c.font, c.alignment = fuente(), envolver
            fila += 1


# ---------------------------------------------------------------------------
def libro_vacio() -> Workbook:
    """El libro en memoria, sin datos (lo usan también los mocks y los tests)."""
    wb = Workbook()
    wb.remove(wb.active)
    rangos = crear_listas(wb)
    crear_leeme(wb)
    for hoja in F.HOJAS:
        crear_hoja_datos(wb, hoja, rangos)
    # La pestaña Listas va al final para que no estorbe.
    actual = wb.sheetnames.index(F.HOJA_LISTAS)
    wb.move_sheet(F.HOJA_LISTAS, offset=len(wb.sheetnames) - 1 - actual)
    wb.active = 0
    return wb


def escribir_filas(wb: Workbook, hoja: F.Hoja, filas: list[dict[str, object]]) -> None:
    """Escribe filas (clave de columna → valor) desde la fila 3, respetando el formato."""
    ws = wb[hoja.nombre]
    claves = [c.clave for c in hoja.columnas]
    for n, fila in enumerate(filas, start=F.PRIMERA_FILA):
        for clave, valor in fila.items():
            if clave not in claves:
                raise KeyError(f"{hoja.nombre}: la columna {clave!r} no existe")
            if hoja.col(clave).tipo == "formula":
                continue
            ws.cell(row=n, column=claves.index(clave) + 1, value=valor)


def generar(destino: Path) -> Path:
    ruta = destino / F.ARCHIVO
    libro_vacio().save(ruta)
    return ruta


def main() -> None:
    destino = Path(sys.argv[1]) if len(sys.argv) > 1 else PLANTILLAS
    if destino.resolve().name == "entregas":
        sys.exit("No generes el libro sobre entregas/: sobrescribirías lo del equipo.")
    destino.mkdir(parents=True, exist_ok=True)
    print(f"✔ {generar(destino)}")


if __name__ == "__main__":
    main()
