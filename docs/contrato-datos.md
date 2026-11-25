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
