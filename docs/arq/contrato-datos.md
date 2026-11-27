# Contrato de Datos — KipuBIM 5D

Esquema estándar desacoplado que permite que **Software (Rodrigo)**, **Civil (Christian)**, **Arquitectura (María y Erick)** e **Industrial (Gabriela)** trabajen en paralelo desde el primer minuto.

---

## 1. Payload de Extracción BIM/CAD (`POST /api/v1/sync`)

Enviado tanto por el **Plugin ligero de Revit/AutoCAD** como generado por el **parser web (`DXF`/`IFC`)**:

```json
{
  "project_id": "edificio-arequipa-01",
  "version": "v1",
  "source": "revit_plugin",
  "timestamp": "2026-11-28T10:30:00-05:00",
  "elements": [
    {
      "element_id": "8492",
      "global_id": "2O2Fr$t4X7Zf8NOew3FLOH",
      "source_type": "bim_3d",
      "category": "Walls",
      "family_name": "Muro_Gen_15cm_Final_v2",
      "level": "Nivel 2",
      "material": "Ladrillo King Kong 18 huecos",
      "geometry": {
        "length_m": 6.20,
        "height_m": 2.80,
        "thickness_m": 0.15,
        "area_m2": 17.36,
        "lateral_area_m2": 34.72,
        "volume_m3": 2.604,
        "bbox_min": [0.0, 0.0, 3.0],
        "bbox_max": [6.2, 0.15, 5.8]
      },
      "hosted_elements": ["9104"]
    }
  ]
}
```

> **Nota para CAD (`DXF` / AutoCAD):** usa el mismo formato con `"source_type": "cad_2d"`, `"category"` mapeado desde la capa (`MUROS`, `COLUMNAS`, `LOSAS`), `"height_m"` proveniente del parámetro de entrepiso definido por el usuario y `"bbox_min"/"bbox_max"` en planta para el cruce 2D vs. 3D.

---

## 2. Catálogo de APUs (`apus_arequipa.json` — Insumo de Civil)

Base determinista de **30 a 40 partidas reales de Arequipa** (estructuras y arquitectura básica):

```json
{
  "code": "OE.2.3.7.1",
  "name": "Concreto en columnas f'c=210 kg/cm2",
  "unit": "m3",
  "source": "CAPECO / Precios Arequipa Nov 2026",
  "unit_price_pen": 485.60,
  "waste_factor_pct": 5.0,
  "labor_hours_per_unit": 4.2,
  "components": {
    "mano_obra_pen": 112.40,
    "materiales_pen": 338.20,
    "equipos_pen": 35.00
  },
  "ghost_dependencies": [
    {
      "code": "OE.2.3.7.2",
      "name": "Encofrado y desencofrado normal en columnas",
      "formula": "lateral_area_m2",
      "unit": "m2"
    },
    {
      "code": "OE.2.3.7.3",
      "name": "Acero corrugado fy=4200 kg/cm2 (estimado por cuantía)",
      "formula": "volume_m3 * 120",
      "unit": "kg",
      "condition": "if_rebar_not_modeled"
    }
  ]
}
```

---

## 2b. Presupuesto Preliminar `Excel` → Códigos del Reglamento (`POST /api/v1/projects/{id}/preliminary`)

Entrada: hoja con columnas `Descripción`, `Unidad`, `Metrado` y (opcional) `Precio Unitario`. Cada línea de texto libre se clasifica contra el catálogo. **De este mapeo depende la detección de omisiones y duplicidades Excel ↔ modelo.**

```json
{
  "row": 7,
  "description_raw": "Conc. col. f'c 210",
  "unit_raw": "m3",
  "quantity": 12.40,
  "classification": {
    "code": "OE.2.3.7.1",
    "name": "Concreto en columnas f'c=210 kg/cm2",
    "confidence": 0.88,
    "requires_engineer_review": false,
    "status": "accepted",
    "evidence": {
      "method": "tfidf_char+word_cosine",
      "normalized_text": "concreto columna fc 210",
      "similarity_top1": 0.88,
      "similarity_top2": 0.52,
      "margin": 0.36,
      "thresholds": { "tau_sim": 0.55, "tau_margin": 0.10, "tau_min": 0.30 },
      "candidates": [
        { "code": "OE.2.3.7.1", "name": "Concreto en columnas f'c=210 kg/cm2", "similarity": 0.88 },
        { "code": "OE.2.3.8.1", "name": "Concreto en vigas f'c=210 kg/cm2", "similarity": 0.52 },
        { "code": "OE.2.3.7.2", "name": "Encofrado y desencofrado normal en columnas", "similarity": 0.31 }
      ]
    }
  }
}
```

- `status`: `accepted` (supera `τ_sim` y `τ_margen`, unidad coherente), `review` (requiere al ingeniero), `no_match` (`s1 < τ_min`) o `confirmed` (validada por el ingeniero vía `POST .../preliminary/{row}/confirm`).
- En las alertas de partida fantasma/omisión, `ai_confidence` es la **confianza de ausencia** = `1 − similitud` de la línea pendiente del Excel más parecida a la partida faltante. Si esa línea supera `τ_min`, la alerta se marca para revisión en lugar de afirmarse.
- `confidence`: puntaje reproducible derivado de `s1` y del margen (ver [arquitectura-modulos.md](./arquitectura-modulos.md#confianza-medible-no-autodeclarada-por-el-llm)); **no** es la autoevaluación de un LLM.
- Las correcciones del ingeniero se guardan como nuevas etiquetas del set de validación.

---

## 3. Respuesta de Auditoría y `Budget Diff` (`v1 → v2`)

```json
{
  "project_id": "edificio-arequipa-01",
  "version": "v2",
  "total_cost_pen": 451650.00,
  "delta_vs_previous_pen": 14850.00,
  "delta_pct": 3.4,
  "alerts": [
    {
      "id": "ALT-001",
      "type": "ghost_item",
      "severity": "high",
      "element_id": "8492",
      "part_code": "OE.3.2.1",
      "norm_reference": "Reglamento Nacional de Metrados — OE.3.2 Revoques y Recubrimientos",
      "ai_confidence": 0.94,
      "ai_evidence": {
        "method": "absence_check",
        "closest_pending_row": null,
        "closest_pending_text": null,
        "closest_similarity": 0.06,
        "thresholds": { "tau_sim": 0.55, "tau_margin": 0.10, "tau_min": 0.30 }
      },
      "requires_engineer_review": false,
      "estimated_impact_pen": 1450.00,
      "message": "Muro #8492 sin partida de tarrajeo en ambas caras (34.72 m2)."
    }
  ],
  "executive_summary": "El presupuesto subió S/ 14,850 (+3.4%) respecto a v1 por ampliación del Muro #8492 en Nivel 2 (+18.4 m2)."
}
```

---

## 4. Evento de Resaltado Inverso (Web App → Plugin Revit vía WebSocket)

Al hacer clic en una alerta o fila del `Budget Diff` en la Web App, el backend envía por WebSocket al plugin local:

```json
{
  "action": "highlight_elements",
  "element_ids": ["8492"],
  "color_rgb": [220, 38, 38],
  "zoom_to_fit": true
}
```

Cada cliente se conecta a `/ws/{project_id}?client=revit|autocad|web`. El resaltado solo llega a los plugins. La web recibe además:

```json
{ "action": "project_updated", "version": "v2" }
```

```json
{ "action": "clients_changed" }
```

Los ids del plano 2D tienen la forma `DXF-<handle>` (ej. `DXF-8C`): el handle del DXF exportado es el mismo del DWG, así que el plugin de AutoCAD encuentra la entidad exacta.

---

## 5. Proyectos (`/api/v1/projects`)

Cada proyecto es un entorno separado. El id cumple `^[a-z0-9][a-z0-9-]{1,62}$` y se guarda dentro del archivo: en Revit, en *Información de proyecto → Número de proyecto*; en AutoCAD, en `DWGPROPS → KipuBIM_Proyecto`.

```json
{
  "project_id": "edificio-arequipa-01",
  "name": "Edificio multifamiliar Arequipa",
  "versions": ["v1", "v2"],
  "latest_total_pen": "91295.54",
  "cad_levels": ["Nivel 2"],
  "has_preliminary": true,
  "has_control": true
}
```

Los montos (`Decimal`) se serializan como texto para no perder precisión.

---

## 6. Plano 2D por nivel (`POST /api/v1/projects/{id}/cad`, multipart)

| Campo | Ejemplo | Uso |
| :--- | :--- | :--- |
| `file` | `planta_nivel2.dxf` | DXF con capas `MUROS`, `COLUMNAS`, `LOSAS` (polilíneas cerradas, metros). |
| `level` | `Nivel 2` | Nivel al que pertenece la planta. |
| `elevation_m` | `3.0` | Cota del nivel. |
| `height_m` | `2.8` | Altura de entrepiso (para áreas y volúmenes de muros y columnas). |
| `slab_thickness_m` | `0.20` | Opcional: volumen de losas. |
| `strict` | `true` | Si el plano tiene errores, no se carga (responde 422 con el reporte). |

Subir otra vez el mismo nivel reemplaza solo ese nivel. `POST …/cad/check` devuelve el mismo reporte sin cargar nada.

---

## 7. Escenarios (`POST /api/v1/projects/{id}/scenarios/evaluate`)

```json
{
  "scenario": {
    "id": "ESC-02",
    "name": "Alza del acero en columnas",
    "kind": "price_change",
    "part_code": "OE.2.3.7.3",
    "component": "materiales_pen",
    "change_pct": 15,
    "assumption": "Alza del acero corrugado",
    "source": "Cotización"
  },
  "crew_size": 8
}
```

`kind` puede ser `price_change` (con `component` y `change_pct`; `part_code` acepta `TODAS`) o `alternative` (con `alternative_code`, que debe tener la misma unidad). La respuesta trae, antes y después: total, horas-hombre, días-cuadrilla y merma por partida, más la lista de supuestos. Todo lo calcula el motor; la IA no interviene.
