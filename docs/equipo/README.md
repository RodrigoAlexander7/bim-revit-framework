# Cómo intercambiamos datos en el equipo

Todo el equipo trabaja en **un solo Google Sheets**, "KipuBIM — Datos del proyecto", que sale de [datos/plantillas/kipubim_datos.xlsx](../../datos/plantillas/kipubim_datos.xlsx). Cada pestaña tiene un dueño, y el color de la pestaña indica de quién es. Nadie, salvo Rodrigo, toca JSON: el sistema lee esta hoja y la convierte al formato interno ([contrato-datos.md](../arq/contrato-datos.md)).

```
Equipo  →  Google Sheets (una pestaña por tema)  →  descargar .xlsx  →  validador / backend
           + Revit y DXF (María, Erick)                                (Rodrigo)
```

## Quién llena qué

| Pestaña | Dueño | Guía |
| :--- | :--- | :--- |
| `APUs`, `Fantasmas`, `Mapeo`, `Descripciones reales`, `Presupuesto control` | **Christian** (azul) | [christian.md](./christian.md) |
| `Errores sembrados` | **Erick con María** (verde) | [erick.md](./erick.md) |
| `Escenarios`, `KPIs`, `Costo de no usar BIM` | **Gabriela** (naranja) | [gabriela.md](./gabriela.md) |
| `Presupuesto preliminar` | **por definir** (gris) | — |
| — (María entrega el modelo, no llena pestañas) | **María** | [maria.md](./maria.md) |

**Orden de dependencias:** Christian llena `APUs` primero. Las listas desplegables de códigos de todas las demás pestañas leen esa columna en vivo, así que una partida que él agrega aparece al instante en las listas de todos. María y Erick tienen que acordar el punto (0,0) antes de empezar.

## Las reglas de oro (iguales para todos)

1. **Cada uno edita solo sus pestañas.**
2. **No se cambian columnas ni nombres de pestañas.** El sistema las busca por su nombre exacto.
3. **Los códigos de partida se eligen de la lista**, nunca se escriben a mano.
4. **Números sin «S/», «%» ni espacios.**
5. **Cada cifra con su fuente o supuesto.** Las bases lo evalúan.
6. **Después del punto de control del viernes, la estructura queda congelada.** Los datos se pueden seguir cambiando; las columnas, no.

---

## Para Rodrigo

### Subir y configurar el Google Sheets (una sola vez)

1. **Subir:** sube `datos/plantillas/kipubim_datos.xlsx` a Drive y ábrelo con **Hojas de cálculo de Google** (o en Sheets: Archivo → Importar → Subir → "Reemplazar hoja de cálculo"). Renómbralo "KipuBIM — Datos del proyecto".
2. **Configuración regional:** Archivo → Configuración → Configuración regional **Perú**. Así todos ven la coma decimal igual.
3. **Proteger cada pestaña para su dueño:** Datos → Proteger hojas y rangos → Hoja → la pestaña → "Restringir quién puede editar" → tú y su dueño. El Excel no trae bloqueos, porque Google Sheets no los respeta igual que Excel. Esto reemplaza el bloqueo de encabezados.
4. **Proteger la pestaña oculta `Listas` y `LEEME`** solo para ti. Para verlas: Ver → Hojas ocultas.
5. **Revisar una lista desplegable al azar:** Datos → Validación de datos → que diga **"Rechazar la entrada"**. Si la importación lo dejó en "Mostrar advertencia", cámbialo.
6. **Compartir** con los cuatro como **Editor**.

> No regeneres el Excel después de subirlo: borrarías lo que ya llenó el equipo. Si cambias la estructura, hazlo a mano en Sheets **y** en [formato.py](../../backend/src/kipubim/datos/formato.py), para que el validador siga coincidiendo.

### Cargar los datos del equipo en el sistema

**Opción 1 — desde la Web App (la más simple):** en Sheets, Archivo → Descargar → Microsoft Excel (.xlsx). En la Web App, pestaña **Datos** del proyecto → "Libro del equipo" → subir el archivo. La web muestra los mensajes del validador agrupados por pestaña; si no hay ❌, el catálogo, los escenarios y los presupuestos quedan cargados.

**Opción 2 — desde la terminal** (guarda el `.xlsx` en `datos/entregas/`), desde `backend/`:

```bash
uv run kipubim-validar
```

```bash
uv run kipubim-convertir ../datos/entregas/archivo.xlsx
```

El validador agrupa los mensajes por pestaña, con su responsable: copia a cada uno su bloque. El conversor no escribe nada si hay ❌; si no los hay, genera `data/apus_arequipa.json`, `data/labeled_descriptions.csv` y `data/team_data.json`.

Regenerar el Excel vacío (solo antes de subirlo):

```bash
uv run kipubim-plantilla
```

### Cómo se convierte cada pestaña

- `APUs` → `code`, `name`, `unit`, `components`, `unit_price_pen` (suma de los componentes), `waste_factor_pct`, `labor_hours_per_unit`, `source`, `norm_reference`, `aliases`.
- `Fantasmas` → `ghost_dependencies`, con `formula = <base> * <factor>` y `assumption` = justificación.
- `Mapeo` → `applies_to.categories` + `material_keywords` y `quantity_formula = <base> * <factor>`.
- `Descripciones reales` → `labeled_descriptions.csv` (`description,unit,code`), para calibrar el clasificador.
- `Escenarios`, `KPIs`, `Costo de no usar BIM`, `Errores sembrados` → `team_data.json`.
- `Presupuesto control` / `Presupuesto preliminar` → el backend los lee directo del `.xlsx` (`kipubim/excel.py`), por nombre de pestaña.

Las etiquetas y su valor interno están en `formato.py` (`BASES`, `CONDICIONES`, `CATEGORIAS_REVIT`). La prueba `tests/test_datos.py` hace la ida y vuelta catálogo → libro → conversor → mismo catálogo.
