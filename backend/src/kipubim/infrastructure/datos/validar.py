"""
Revisa el libro de datos del equipo y explica los problemas en español.

Uso (desde backend/):
    uv run kipubim-validar [archivo.xlsx ...]

Flujo con Google Sheets: Archivo → Descargar → Microsoft Excel (.xlsx), y
correr este script sobre el archivo descargado (el nombre no importa). Sin
argumentos revisa todos los .xlsx de la carpeta datos/entregas/. La Web App
usa la misma validación al subir el libro (POST /api/v1/team-data).

Los mensajes salen agrupados por pestaña, con su responsable, para que se
puedan reenviar tal cual a cada persona.

- ERROR: hay que corregirlo antes de usar los datos.
- AVISO: puede estar bien, pero conviene revisarlo.

Sale con código 1 si hay errores (útil para automatizar).
"""

from __future__ import annotations

import re
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import BinaryIO

from openpyxl import load_workbook
from openpyxl.worksheet.worksheet import Worksheet

from . import ENTREGAS
from . import formato as F

Fila = dict[str, object]
GENERAL = "General"


# ---------------------------------------------------------------------------
# Reporte agrupado por pestaña
# ---------------------------------------------------------------------------
@dataclass
class Mensajes:
    errores: list[tuple[int, str]] = field(default_factory=list)
    avisos: list[tuple[int, str]] = field(default_factory=list)


@dataclass
class Reporte:
    por_hoja: dict[str, Mensajes] = field(default_factory=dict)

    def _agregar(self, tipo: str, hoja: str, fila: int | None, col: F.Columna | None,
                 msg: str) -> None:
        donde = []
        if fila is not None:
            donde.append(f"fila {fila}")
        if col is not None:
            donde.append(f"«{col.encabezado}»")
        texto = f"{', '.join(donde)}: {msg}" if donde else msg
        destino = self.por_hoja.setdefault(hoja, Mensajes())
        getattr(destino, tipo).append((fila or 0, texto))

    def error(self, hoja: str, msg: str, fila: int | None = None,
              col: F.Columna | None = None) -> None:
        self._agregar("errores", hoja, fila, col, msg)

    def aviso(self, hoja: str, msg: str, fila: int | None = None,
              col: F.Columna | None = None) -> None:
        self._agregar("avisos", hoja, fila, col, msg)

    @property
    def total_errores(self) -> int:
        return sum(len(m.errores) for m in self.por_hoja.values())

    @property
    def total_avisos(self) -> int:
        return sum(len(m.avisos) for m in self.por_hoja.values())

    def _ordenadas(self) -> list[str]:
        orden = [GENERAL] + [h.nombre for h in F.HOJAS]
        return sorted(self.por_hoja, key=lambda h: orden.index(h) if h in orden else 99)

    def como_dict(self) -> dict:
        """Reporte serializable (lo muestra la Web App)."""
        duenos = {h.nombre: h.dueno for h in F.HOJAS}
        return {
            "total_errores": self.total_errores,
            "total_avisos": self.total_avisos,
            "pestanas": [
                {
                    "pestana": hoja,
                    "responsable": duenos.get(hoja),
                    "errores": [t for _, t in sorted(self.por_hoja[hoja].errores)],
                    "avisos": [t for _, t in sorted(self.por_hoja[hoja].avisos)],
                }
                for hoja in self._ordenadas()
            ],
        }

    def imprimir(self) -> None:
        duenos = {h.nombre: h.dueno for h in F.HOJAS}
        for hoja in self._ordenadas():
            m = self.por_hoja[hoja]
            responsable = f"  ({duenos[hoja]})" if hoja in duenos else ""
            print(f"\n━━ {hoja}{responsable}")
            for _, e in sorted(m.errores, key=lambda t: t[0]):
                print(f"  ❌ {e}")
            for _, a in sorted(m.avisos, key=lambda t: t[0]):
                print(f"  ⚠️  {a}")
            if not m.errores:
                print("  ✅ Sin errores (revisa los avisos).")


# ---------------------------------------------------------------------------
# Lectura y comprobaciones genéricas
# ---------------------------------------------------------------------------
def limpiar(valor: object) -> object:
    if isinstance(valor, str):
        valor = valor.strip()
        return valor or None
    return valor


def es_formula(valor: object) -> bool:
    return isinstance(valor, str) and valor.startswith("=")


def leer_hoja(ws: Worksheet, hoja: F.Hoja, rep: Reporte) -> list[tuple[int, Fila]] | None:
    """Comprueba encabezados y devuelve las filas con datos (desde la fila 3)."""
    for i, col in enumerate(hoja.columnas, start=1):
        real = limpiar(ws.cell(row=F.FILA_ENCABEZADO, column=i).value)
        if real != col.titulo:
            rep.error(hoja.nombre, f"la columna {i} debería llamarse «{col.titulo}» pero dice "
                      f"«{real}». No cambies ni muevas encabezados: si se movió algo, "
                      "vuelve atrás con Archivo → Historial de versiones.")
            return None
    extra = limpiar(ws.cell(row=F.FILA_ENCABEZADO, column=len(hoja.columnas) + 1).value)
    if extra:
        rep.aviso(hoja.nombre, f"hay una columna extra «{extra}»; será ignorada.")

    filas = []
    for n in range(F.PRIMERA_FILA, ws.max_row + 1):
        datos = {c.clave: limpiar(ws.cell(row=n, column=i).value)
                 for i, c in enumerate(hoja.columnas, start=1)}
        # Las fórmulas (y sus resultados al bajar de Sheets) no cuentan como datos.
        llenadas = [v for k, v in datos.items()
                    if v is not None and not es_formula(v) and hoja.col(k).tipo != "formula"]
        if llenadas:
            filas.append((n, datos))
    return filas


def a_numero(valor: object, hoja: str, n: int, col: F.Columna, rep: Reporte) -> float | None:
    if valor is None:
        return None
    if isinstance(valor, bool):
        rep.error(hoja, f"«{valor}» no es un número.", n, col)
        return None
    if isinstance(valor, (int, float)):
        return float(valor)
    texto = str(valor)
    if re.fullmatch(r"-?[\d.,\s]+", texto.replace("S/", "").replace("%", "")):
        rep.error(hoja, f"«{texto}» está guardado como texto, no como número. Bórralo y "
                  "escríbelo de nuevo solo con dígitos (sin «S/», «%» ni espacios).", n, col)
    else:
        rep.error(hoja, f"«{texto}» no es un número.", n, col)
    return None


def revisar_generico(hoja: F.Hoja, filas: list[tuple[int, Fila]], rep: Reporte) -> None:
    """Reglas que salen directo de formato.py: obligatorias, números, listas, únicos."""
    vistos: dict[str, dict[object, int]] = {c.clave: {} for c in hoja.columnas if c.unica}
    for n, fila in filas:
        for col in hoja.columnas:
            if col.tipo == "formula":
                continue
            v = fila[col.clave]
            if v is None:
                if col.obligatoria:
                    rep.error(hoja.nombre, "está vacía y es obligatoria.", n, col)
                continue
            if col.tipo == "numero":
                num = a_numero(v, hoja.nombre, n, col, rep)
                fila[col.clave] = num
                if num is not None:
                    if col.minimo is not None and num < col.minimo:
                        rep.error(hoja.nombre, f"{num:g} es menor que {col.minimo:g}.", n, col)
                    if col.maximo is not None and num > col.maximo:
                        rep.error(hoja.nombre, f"{num:g} es mayor que {col.maximo:g}.", n, col)
            elif col.tipo == "lista":
                opciones = F.LISTAS[col.lista]
                if v not in opciones:
                    parecido = next((o for o in opciones
                                     if str(o).lower() == str(v).lower()), None)
                    sugerencia = (f"¿Quisiste decir «{parecido}»?" if parecido
                                  else f"Usa uno de: {', '.join(map(str, opciones))}.")
                    rep.error(hoja.nombre, f"«{v}» no está en la lista. {sugerencia}", n, col)
            elif col.tipo == "codigo" or col.formato_codigo:
                if not (col.permite_todas and v == F.TODAS) and \
                        not re.fullmatch(F.CODIGO_REGEX, str(v)):
                    rep.error(hoja.nombre, f"«{v}» no tiene forma de código (ej. OE.2.3.7.1).",
                              n, col)
            if col.unica:
                if v in vistos[col.clave]:
                    rep.error(hoja.nombre, f"«{v}» está repetido (ya aparece en la fila "
                              f"{vistos[col.clave][v]}).", n, col)
                else:
                    vistos[col.clave][v] = n


def leer(wb, hoja: F.Hoja, rep: Reporte) -> list[tuple[int, Fila]]:
    if hoja.nombre not in wb.sheetnames:
        rep.error(GENERAL, f"no existe la pestaña «{hoja.nombre}». No renombres pestañas.")
        return []
    filas = leer_hoja(wb[hoja.nombre], hoja, rep)
    if filas is None:
        return []
    revisar_generico(hoja, filas, rep)
    return filas


# ---------------------------------------------------------------------------
# Catálogo (pestaña APUs): lo usan todas las demás
# ---------------------------------------------------------------------------
@dataclass
class Partida:
    unidad: object
    precio: float | None


Catalogo = dict[str, Partida]


def en_catalogo(v: object, hoja: F.Hoja, n: int, clave: str, catalogo: Catalogo,
                rep: Reporte, *, grave: bool = True) -> None:
    col = hoja.col(clave)
    if v is None or not catalogo or (col.permite_todas and v == F.TODAS):
        return
    if str(v) not in catalogo:
        msg = f"el código «{v}» no está en la pestaña APUs."
        (rep.error if grave else rep.aviso)(hoja.nombre, msg, n, col)


def revisar_apus(wb, rep: Reporte) -> Catalogo:
    hoja = F.APUS
    catalogo: Catalogo = {}
    filas = leer(wb, hoja, rep)
    for n, f in filas:
        if f["codigo"] is None:
            continue
        comps = [f[k] for k in ("mano_obra", "materiales", "equipos")]
        completo = all(isinstance(c, float) for c in comps)
        total = sum(c for c in comps if isinstance(c, float))
        if completo and total == 0:
            rep.error(hoja.nombre, "mano de obra, materiales y equipos suman 0.", n)
        precio_celda = f["precio_unitario"]
        if isinstance(precio_celda, (int, float)) and completo and \
                abs(precio_celda - total) > 0.01:
            rep.aviso(hoja.nombre, f"dice {precio_celda:g}, pero la suma de componentes da "
                      f"{total:.2f}. ¿Alguien escribió encima de la fórmula? Se usará la suma.",
                      n, hoja.col("precio_unitario"))
        merma = f["merma"]
        if isinstance(merma, float) and 0 < merma < 1:
            rep.aviso(hoja.nombre, f"{merma:g} significa {merma:g} %, no {merma * 100:g} %. "
                      "¿Es correcto?", n, hoja.col("merma"))
        if f["fecha"] is None:
            rep.aviso(hoja.nombre, "sin fecha del precio.", n, hoja.col("fecha"))
        # Si el código está repetido vale la primera fila (el duplicado ya es error).
        # Si algún componente no es número, el precio queda desconocido.
        catalogo.setdefault(str(f["codigo"]),
                            Partida(f["unidad"], round(total, 2) if completo else None))
    if not filas:
        rep.aviso(hoja.nombre, "no tiene partidas todavía. Las demás pestañas dependen de "
                  "esta, así que conviene llenarla primero.")
    return catalogo


def revisar_fantasmas(wb, rep: Reporte, catalogo: Catalogo) -> None:
    hoja = F.FANTASMAS
    pares: dict[tuple, int] = {}
    for n, f in leer(wb, hoja, rep):
        for clave in ("padre", "fantasma"):
            if f[clave] is not None and str(f[clave]) not in catalogo:
                rep.error(hoja.nombre, f"«{f[clave]}» no tiene fila con precio en APUs.",
                          n, hoja.col(clave))
        if f["padre"] is not None and f["padre"] == f["fantasma"]:
            rep.error(hoja.nombre, "la partida fantasma es la misma que la principal.", n)
        par = (f["padre"], f["fantasma"])
        if par in pares:
            rep.error(hoja.nombre, f"esta regla ya está en la fila {pares[par]}.", n)
        pares.setdefault(par, n)
        fant = catalogo.get(str(f["fantasma"]))
        if fant and f["base"] in F.UNIDAD_DE_BASE and f["factor"] == 1:
            unidad_base = F.UNIDAD_DE_BASE[f["base"]]
            if fant.unidad != unidad_base:
                rep.aviso(hoja.nombre, f"la medida «{f['base']}» está en {unidad_base} y la "
                          f"partida fantasma en {fant.unidad}, pero el factor es 1. ¿Falta el "
                          "factor de conversión?", n)
        if f["justificacion"] is None:
            rep.aviso(hoja.nombre, "sin justificación: el jurado pide supuestos y fuentes "
                      "explícitos.", n)


def revisar_mapeo(wb, rep: Reporte, catalogo: Catalogo) -> None:
    hoja = F.MAPEO
    filas = leer(wb, hoja, rep)
    base_de_partida: dict[str, tuple[object, int]] = {}
    sin_filtro: dict[object, int] = {}
    for n, f in filas:
        partida = None if f["partida"] is None else str(f["partida"])
        if partida is not None and partida not in catalogo:
            rep.error(hoja.nombre, f"«{partida}» no tiene fila con precio en APUs.", n,
                      hoja.col("partida"))
        # El motor guarda una sola fórmula de metrado por partida.
        if partida is not None and f["base"] is not None:
            medida = (f["base"], f["factor"] if isinstance(f["factor"], float) else 1.0)
            previa = base_de_partida.setdefault(partida, (medida, n))
            if previa[0] != medida:
                (base, factor), fila = previa
                rep.error(hoja.nombre, f"la partida {partida} ya se mide por «{base}» × "
                          f"{factor:g} en la fila {fila}. Una partida solo puede medirse de "
                          "una forma.", n, hoja.col("base"))
        if f["categoria"] is not None and f["filtro"] is None:
            sin_filtro.setdefault(f["categoria"], n)
    for n, f in filas:
        primera = sin_filtro.get(f["categoria"])
        if primera is not None and primera != n:
            rep.aviso(hoja.nombre, f"la fila {primera} tiene la misma categoría sin filtro de "
                      "material, así que puede quedarse con todos los elementos. Ponle un "
                      "filtro a cada fila.", n)
    if not filas:
        rep.aviso(hoja.nombre, "está vacía: sin ella el motor no sabe qué partida cobrar por "
                  "cada elemento.")


def revisar_descripciones(wb, rep: Reporte, catalogo: Catalogo) -> None:
    hoja = F.DESCRIPCIONES
    filas = leer(wb, hoja, rep)
    for n, f in filas:
        en_catalogo(f["codigo"], hoja, n, "codigo", catalogo, rep)
    if len(filas) < 40:
        rep.aviso(hoja.nombre, f"tiene {len(filas)} líneas. Hacen falta unas 40 para medir "
                  "con seriedad qué tan bien acierta la IA.")


def revisar_errores(wb, rep: Reporte, catalogo: Catalogo) -> None:
    hoja = F.ERRORES
    filas = leer(wb, hoja, rep)
    for n, f in filas:
        if f["donde"] == "Modelo Revit":
            eid = f["element_id"]
            if eid is None:
                rep.error(hoja.nombre, "el error está en el modelo: falta el ElementId.", n,
                          hoja.col("element_id"))
            elif not re.fullmatch(r"\d+", str(eid).removesuffix(".0")):
                rep.error(hoja.nombre, f"«{eid}» no parece un ElementId (deben ser solo "
                          "dígitos).", n, hoja.col("element_id"))
        if f["donde"] == "Plano DXF" and f["capa"] is None:
            rep.error(hoja.nombre, "el error está en el plano: falta la capa DXF.", n,
                      hoja.col("capa"))
        en_catalogo(f["partida"], hoja, n, "partida", catalogo, rep)
        if f["impacto"] is None:
            rep.aviso(hoja.nombre, "sin impacto en S/: sin él no se puede comprobar la alerta.",
                      n, hoja.col("impacto"))
    if not filas:
        rep.aviso(hoja.nombre, "no tiene errores anotados todavía.")


def revisar_escenarios(wb, rep: Reporte, catalogo: Catalogo) -> None:
    hoja = F.ESCENARIOS
    filas = leer(wb, hoja, rep)
    for n, f in filas:
        en_catalogo(f["partida"], hoja, n, "partida", catalogo, rep)
        if f["tipo"] == "Variación de precio":
            for clave in ("componente", "variacion"):
                if f[clave] is None:
                    rep.error(hoja.nombre, "obligatoria en una variación de precio.", n,
                              hoja.col(clave))
            if f["alternativa"] is not None:
                rep.aviso(hoja.nombre, "se ignora en una variación de precio.", n,
                          hoja.col("alternativa"))
        elif f["tipo"] == "Alternativa constructiva":
            if f["alternativa"] is None:
                rep.error(hoja.nombre, "obligatoria en una alternativa constructiva.", n,
                          hoja.col("alternativa"))
            elif f["alternativa"] == f["partida"]:
                rep.error(hoja.nombre, "es la misma partida que la afectada.", n,
                          hoja.col("alternativa"))
            if f["partida"] == F.TODAS:
                rep.error(hoja.nombre, "una alternativa constructiva reemplaza una partida "
                          "concreta, no TODAS.", n, hoja.col("partida"))
            en_catalogo(f["alternativa"], hoja, n, "alternativa", catalogo, rep)
    if not filas:
        rep.aviso(hoja.nombre, "no tiene escenarios todavía.")


def revisar_presupuesto(wb, hoja: F.Hoja, rep: Reporte, catalogo: Catalogo) -> None:
    es_control = hoja is F.CONTROL
    filas = leer(wb, hoja, rep)
    vistos: dict[object, int] = {}
    for n, f in filas:
        cod = f["codigo"]
        en_catalogo(cod, hoja, n, "codigo", catalogo, rep, grave=es_control)
        partida = catalogo.get(str(cod))
        if partida:
            if f["unidad"] is not None and f["unidad"] != partida.unidad:
                rep.error(hoja.nombre, f"«{f['unidad']}» no coincide con la unidad de APUs "
                          f"({partida.unidad}).", n, hoja.col("unidad"))
            precio = f["precio"]
            if es_control and isinstance(precio, float) and partida.precio and \
                    abs(precio - partida.precio) / partida.precio > 0.005:
                rep.aviso(hoja.nombre, f"{precio:.2f} difiere de APUs ({partida.precio:.2f}). "
                          "Si es a propósito, anota el motivo en Notas.", n, hoja.col("precio"))
        if cod in vistos:
            rep.aviso(hoja.nombre, f"«{cod}» ya aparece en la fila {vistos[cod]}. Si es un "
                      "error sembrado, anótalo en la pestaña Errores sembrados.", n,
                      hoja.col("codigo"))
        vistos.setdefault(cod, n)
    if not filas:
        rep.aviso(hoja.nombre, "no tiene partidas todavía.")


# ---------------------------------------------------------------------------
def validar(fuente: Path | BinaryIO) -> Reporte:
    rep = Reporte()
    wb = load_workbook(fuente)
    conocidas = {h.nombre for h in F.HOJAS} | {F.HOJA_LEEME, F.HOJA_LISTAS}
    for nombre in wb.sheetnames:
        if nombre not in conocidas:
            rep.aviso(GENERAL, f"la pestaña «{nombre}» no es del formato; se ignora.")

    catalogo = revisar_apus(wb, rep)
    revisar_fantasmas(wb, rep, catalogo)
    revisar_mapeo(wb, rep, catalogo)
    revisar_descripciones(wb, rep, catalogo)
    revisar_errores(wb, rep, catalogo)
    revisar_escenarios(wb, rep, catalogo)
    leer(wb, F.KPIS, rep)
    leer(wb, F.NO_BIM, rep)
    revisar_presupuesto(wb, F.CONTROL, rep, catalogo)
    # El preliminar es texto libre a propósito: solo reglas genéricas (descripción y metrado).
    if not leer(wb, F.PRELIMINAR, rep):
        rep.aviso(F.PRELIMINAR.nombre, "no tiene partidas todavía.")
    return rep


def main() -> int:
    rutas = [Path(a) for a in sys.argv[1:]] or [ENTREGAS]
    archivos: list[Path] = []
    for r in rutas:
        if not r.exists():
            print(f"No existe {r}.")
            return 2
        archivos += sorted(p for p in r.glob("*.xlsx") if not p.name.startswith("~$")) \
            if r.is_dir() else [r]
    if not archivos:
        print("No encontré archivos .xlsx para revisar.")
        return 2

    hubo_errores = False
    for ruta in archivos:
        print(f"\n████ {ruta.name}")
        rep = validar(ruta)
        rep.imprimir()
        print(f"\nResumen de {ruta.name}: {rep.total_errores} error(es), "
              f"{rep.total_avisos} aviso(s).")
        if rep.total_errores:
            hubo_errores = True
            print("Corrige los errores (❌) en Google Sheets y vuelve a descargar.")
    return 1 if hubo_errores else 0


if __name__ == "__main__":
    sys.exit(main())
