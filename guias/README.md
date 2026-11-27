# Cómo intercambiamos datos en el equipo

Todo el equipo trabaja en **un solo Google Sheets**, "KipuBIM — Datos del proyecto", que sale de [plantillas/kipubim_datos.xlsx](../plantillas/kipubim_datos.xlsx). Cada pestaña tiene un dueño, y el color de la pestaña indica de quién es. Nadie, salvo Rodrigo, toca JSON: el sistema lee esta hoja y la convierte al formato interno ([contrato-datos.md](../docs/arq/contrato-datos.md)).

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

1. **Subir:** sube `plantillas/kipubim_datos.xlsx` a Drive y ábrelo con **Hojas de cálculo de Google** (o en Sheets: Archivo → Importar → Subir → "Reemplazar hoja de cálculo"). Renómbralo "KipuBIM — Datos del proyecto".
2. **Configuración regional:** Archivo → Configuración → Configuración regional **Perú**. Así todos ven la coma decimal igual.
3. **Proteger cada pestaña para su dueño:** Datos → Proteger hojas y rangos → Hoja → la pestaña → "Restringir quién puede editar" → tú y su dueño. El Excel no trae bloqueos, porque Google Sheets no los respeta igual que Excel. Esto reemplaza el bloqueo de encabezados.
4. **Proteger la pestaña oculta `Listas` y `LEEME`** solo para ti. Para verlas: Ver → Hojas ocultas.
5. **Revisar una lista desplegable al azar:** Datos → Validación de datos → que diga **"Rechazar la entrada"**. Si la importación lo dejó en "Mostrar advertencia", cámbialo.
6. **Compartir** con los cuatro como **Editor**.

> No regeneres el Excel después de subirlo: borrarías lo que ya llenó el equipo. Si cambias la estructura, hazlo a mano en Sheets **y** en [tools/formato.py](../tools/formato.py), para que el validador siga coincidiendo.

### Validar lo que llenó el equipo

En Sheets: Archivo → Descargar → Microsoft Excel (.xlsx). Guarda el archivo en `entregas/` y corre:

```bash
uv run --no-project --with openpyxl python tools/validar.py
```

La salida viene agrupada por pestaña, con su responsable. Copia a cada uno su bloque: los mensajes están pensados para alguien que no programa.

Regenerar el Excel vacío (solo antes de subirlo):

```bash
uv run --no-project --with openpyxl python tools/generar_plantillas.py
```

### Cómo encaja con `backend/`

- **Presupuestos:** sube el mismo `.xlsx` descargado a `POST /preliminary` y a `POST /control`. El lector (`kipubim/excel.py`) busca las pestañas `Presupuesto preliminar` y `Presupuesto control`; si no las encuentra (por ejemplo, un export de S10), lee la primera hoja. La fila de ejemplo no tiene metrado, así que no se cuenta.
- **Catálogo:** todavía falta el conversor del `.xlsx` a `apus_arequipa.json`. Cada pestaña se convierte así:
  - `APUs` → `code`, `name`, `unit`, `components`, `unit_price_pen` (suma de los componentes), `waste_factor_pct`, `labor_hours_per_unit`, `source`, `norm_reference`, `aliases`.
  - `Fantasmas` → `ghost_dependencies`, con `formula = <base> * <factor>` y `assumption` = justificación.
  - `Mapeo` → `applies_to.categories` + `material_keywords` y `quantity_formula` de la partida.
  - `Descripciones reales` → `data/labeled_descriptions.csv` (`description,unit,code`).
- Las etiquetas y su valor interno están en `formato.py` (`BASES`, `CONDICIONES`, `CATEGORIAS_REVIT`).
