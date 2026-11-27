# KipuBIM 5D — Backend

Motor determinista de presupuestos + auditoría asistida por IA + Budget Diff + API (FastAPI).
Implementa el [contrato de datos](../docs/contrato-datos.md) y la [arquitectura](../docs/arquitectura-modulos.md).

## Uso rápido

```bash
cd backend
uv sync
uv run python scripts/build_samples.py   # caso de prueba sintético en samples/
uv run pytest                            # tests (incluye el flujo completo de la demo)
uv run kipubim-eval                      # calibración del clasificador sobre el set etiquetado
uv run uvicorn kipubim.api:app --reload  # API en http://127.0.0.1:8000/docs
```

Catálogo alternativo: `KIPUBIM_CATALOG=data/apus_arequipa.json uv run uvicorn kipubim.api:app`.

## Módulos (`src/kipubim/`)

| Módulo | Qué hace |
| :--- | :--- |
| `models.py` | Contrato JSON único (pydantic). Montos en `Decimal`. |
| `catalog.py` | Carga y **valida** el catálogo de APUs (fórmulas, condiciones, partidas fantasma con APU propio). |
| `formulas.py` | Evaluador de fórmulas de metrado **sin `eval`** (solo + − × ÷, `min`, `max`). Si falta un dato, falla en vez de inventarlo. |
| `engine.py` | Motor determinista: elemento → partida base (regla o IA) → partidas fantasma → `BudgetLine` trazable. |
| `classifier.py` | Texto libre → código del Reglamento. Similitud `s1`, margen `s1 − s2`, umbrales explícitos y estado `accepted / review / no_match`. |
| `evaluation.py` | Mide precisión, cobertura y top-3 sobre un set etiquetado y recomienda umbrales (`kipubim-eval`). |
| `excel.py` | Lee el Excel preliminar o de control (detecta encabezados) y clasifica cada línea. |
| `audit.py` | Alertas: duplicados (IoU 3D), doble cobro, desfase de metrado, partidas fantasma/omisiones, desfase 2D/3D. |
| `diff.py` | Budget Diff v1 → v2 por elemento y por partida, resumen ejecutivo y tabla de contraste vs. control. |
| `service.py` / `api.py` | Estado en memoria por proyecto, endpoints REST y WebSocket de resaltado para Revit. |

## Endpoints

| Método | Ruta | Uso |
| :--- | :--- | :--- |
| `POST` | `/api/v1/sync` | Payload del plugin Revit o del parser (si todos los elementos son `cad_2d`, se guarda como plano 2D). |
| `POST` | `/api/v1/projects/{id}/preliminary` | Sube el Excel preliminar (multipart `file`). Devuelve cada línea con su clasificación y evidencia. |
| `POST` | `/api/v1/projects/{id}/preliminary/{row}/confirm` | El ingeniero confirma o corrige el código de una fila (`{"code": "OE.2.3.8.2"}`). |
| `POST` | `/api/v1/projects/{id}/control` | Sube el presupuesto de control (Excel/S10 exportado). |
| `GET` | `/api/v1/projects/{id}/budget?version=` | Presupuesto con todas las líneas trazables. |
| `GET` | `/api/v1/projects/{id}/audit?version=` | Alertas + total + delta + resumen ejecutivo. |
| `GET` | `/api/v1/projects/{id}/diff?from_version=&to_version=` | Budget Diff (por defecto, última versión vs. la anterior). |
| `GET` | `/api/v1/projects/{id}/contrast?version=&tolerance_pct=` | Tabla de contraste contra el control. |
| `POST` | `/api/v1/projects/{id}/highlight` | Envía `highlight_elements` a los clientes conectados en `WS /ws/{id}` (plugin Revit, web). |

## Confianza medible

Ver [arquitectura-modulos.md → Confianza medible](../docs/arquitectura-modulos.md#confianza-medible-no-autodeclarada-por-el-llm).

- Vectorización: TF-IDF híbrido (n-gramas de caracteres + palabras), offline y determinista. Se puede cambiar por embeddings semánticos implementando el protocolo `Embedder`.
- `confidence = s1 × min(1, margen / τ_margen)`.
- Umbrales por defecto `τ_sim = 0.55`, `τ_margen = 0.10`, `τ_min = 0.30`. Con el set de ejemplo dan 100 % de precisión en lo aceptado y 92 % de cobertura (50 descripciones). **Esa cifra no sirve para el jurado:** hay que recalcularla con el set real de Civil (`uv run kipubim-eval --labeled data/labeled_descriptions.csv`).

## Datos: qué es de ejemplo y qué falta

| Archivo | Estado | Responsable |
| :--- | :--- | :--- |
| `data/apus_catalogo.sample.json` | **Ejemplo**: precios, cuantías y códigos NO reales. | Civil → `apus_arequipa.json` |
| `data/labeled_descriptions.sample.csv` | **Ejemplo** (50 líneas). | Civil → descripciones reales de presupuestos de Arequipa |
| `samples/*` | Caso **sintético** generado por `scripts/build_samples.py`. | Arquitectura → exportación real v1/v2 desde Revit + DXF |

Supuestos del motor: las mermas están dentro de los insumos de cada APU (no se vuelven a aplicar sobre el metrado). Las cuantías de acero y los factores de excavación son supuestos declarados en cada partida fantasma.
