# KipuBIM 5D — Backend

Motor determinista de presupuestos, auditoría BIM + IA verificada, Budget Diff, escenarios y API (FastAPI). Implementa el [contrato de datos](../docs/arq/contrato-datos.md); el diseño completo está en el [SDD](../docs/arq/SDD.md).

## Uso rápido

Instalar dependencias (Python 3.11+, [uv](https://docs.astral.sh/uv/)):

```bash
uv sync
```

Levantar todo (API + WebSocket + Web App compilada) en http://localhost:8000:

```bash
uv run kipubim-serve
```

Pruebas y estilo:

```bash
uv run pytest
```

```bash
uv run ruff check src tests scripts
```

Regenerar los mocks coherentes (JSON v1/v2, DXF, libro del equipo lleno):

```bash
uv run python scripts/build_samples.py
```

Documentación interactiva de la API: http://localhost:8000/docs

## Configuración (`backend/.env`)

Copia `.env.example` como `.env`. El `.env` está en `.gitignore`.

| Variable | Por defecto | Uso |
| :--- | :--- | :--- |
| `GEMINI_API_KEY` | vacío | Sin clave, todo funciona igual con plantillas deterministas. |
| `GEMINI_MODEL` | `gemini-4-hydrogen` | Modelo de Gemini. |
| `GEMINI_TIMEOUT_S` | `20` | Tiempo máximo por respuesta. |
| `KIPUBIM_CATALOG` | catálogo de ejemplo | Catálogo inicial (si el equipo sube su libro, se usa el convertido). |
| `KIPUBIM_DATA_DIR` | `var/` | Proyectos, versiones, datos del equipo y caché de IA. |
| `KIPUBIM_WEB_DIST` | `../web/build` | Build de la Web App que sirve el backend. |

## Arquitectura limpia (`src/kipubim/`)

`interfaces → infrastructure → application → domain`. El test `tests/test_architecture.py` lo hace cumplir.

| Capa | Módulos | Responsabilidad |
| :--- | :--- | :--- |
| `domain/` | `models`, `catalog`, `formulas`, `engine`, `audit`, `diff`, `scenarios`, `exam`, `classifier`, `evaluation`, `preliminary` | Reglas de negocio puras: contrato, motor determinista (`Decimal`), auditoría, Budget Diff, escenarios, autoevaluación, clasificador con confianza medida. Sin I/O. |
| `application/` | `service` (KipuService), `ports`, `narrative` | Casos de uso; puertos `ProjectRepository`, `BudgetReader`, `TextGenerator`; política de IA verificada. |
| `infrastructure/` | `store`, `excel`, `dxf`, `gemini`, `catalog_file`, `labeled_file`, `settings`, `datos/` | Adaptadores: disco, Excel, DXF (ezdxf), Gemini (REST + caché), `.env`, libro del equipo. |
| `interfaces/` | `api`, `cli`, `serve` | FastAPI (raíz de composición), comandos de terminal. |

## Comandos

| Comando | Qué hace |
| :--- | :--- |
| `uv run kipubim-serve` | Servidor de la demo (escucha en 0.0.0.0:8000 para que los plugins de otra PC se conecten). |
| `uv run kipubim-dxf plano.dxf --nivel "Nivel 2"` | Revisa un DXF con las reglas del equipo. |
| `uv run kipubim-plantilla` | Genera el libro vacío del equipo (`datos/plantillas/`). |
| `uv run kipubim-validar [archivo.xlsx]` | Valida el libro del equipo (mensajes por pestaña y responsable). |
| `uv run kipubim-convertir archivo.xlsx` | Convierte el libro a `data/apus_arequipa.json`, `labeled_descriptions.csv`, `team_data.json`. |
| `uv run kipubim-eval [--labeled …]` | Precisión y cobertura del clasificador; recomienda umbrales. |

## Endpoints

La lista completa está en el [SDD §9](../docs/arq/SDD.md#9-interfaces) y en `/docs`. Los principales:

| Método | Ruta | Uso |
| :--- | :--- | :--- |
| `GET/POST` | `/api/v1/projects` | Proyectos (entornos separados). |
| `GET` | `/api/v1/projects/{id}/inputs` | Inventario persistido de insumos cargados (versiones 3D, niveles DXF, preliminar, control, catálogo). |
| `GET` | `/api/v1/projects/{id}/files/{model\|cad\|preliminary\|control}` | Descarga de archivos originales/JSON guardados en el proyecto. |
| `POST` | `/api/v1/sync` | Payload del plugin Revit o JSON (plan B). Avisa a la web por WebSocket. |
| `POST` | `/api/v1/projects/{id}/cad` | DXF por nivel (estricto: si no cumple las reglas, 422 con el reporte). |
| `GET/POST` | `/api/v1/projects/{id}/control` | Lectura y carga del presupuesto de control (S10/Excel). |
| `POST/GET` | `/api/v1/team-data` · `/team-data/file` | Libro del equipo: valida, convierte, recalcula y permite descarga del `.xlsx`. |
| `GET` | `/api/v1/projects/{id}/audit` · `/audit/report` | Alertas · informe (IA verificada o plantilla). |
| `GET` | `/api/v1/projects/{id}/preliminary/audit` | Auditoría independiente del Excel preliminar (5 reglas: duplicidad, sin código, unidad, precio, aritmética). |
| `POST` | `/api/v1/projects/{id}/preliminary/ai-assist` | Segunda opinión masiva de Gemini sobre filas pendientes del Excel preliminar. |
| `POST` | `/api/v1/projects/{id}/chat` | Asistente contextual con hechos calculados + citas RAG de la Norma R.D. 073-2010. |
| `GET/PUT/POST` | `/api/v1/projects/{id}/phases` · `/phases/upload` · `/phases/template` | Fases constructivas (`F1..F4`), Gantt editable, carga Excel/CSV y Flujo de Caja (Curva S). |
| `GET` | `/api/v1/market` · `/api/v1/projects/{id}/risk` | Tipo de cambio oficial BCRP + regiones INEI + Simulación Monte Carlo (`P50/P80/P95`, Tornado y dictamen IA). |
| `GET` | `/api/v1/norma/status` · `/api/v1/norma/search` | Buscador RAG sobre `data/NORMA TÉCNICA - METRADOS PARA OBRAS DE EDIFICACION.pdf`. |
| `GET` | `/api/v1/projects/{id}/expediente.{xlsx\|pdf\|typ}` | Exportación de Expediente Técnico en Excel (5 hojas con fórmulas) y PDF oficial compilado con Typst. |
| `GET` | `/api/v1/projects/{id}/diff` · `/diff/report` | Budget Diff · informe. |
| `GET/POST` | `/api/v1/projects/{id}/scenarios` · `/scenarios/evaluate` | Escenarios del equipo · simulación. |
| `GET` | `/api/v1/projects/{id}/exam` | Autoevaluación con los errores sembrados. |
| `POST` | `/api/v1/projects/{id}/highlight` | Resaltado en Revit/AutoCAD (WS `/ws/{id}?client=…`). |

## IA: nunca calcula, nunca decide sola, siempre se verifica

- **Informes:** Gemini recibe hechos ya calculados (cifras formateadas por el motor). Cada número de su texto se compara con los hechos; si aparece uno que no está, el texto se descarta y se usa la plantilla. La web muestra la procedencia («Redactado por IA · cifras verificadas» o «Plantilla determinista»).
- **Segunda opinión (individual y masiva):** para líneas del Excel en revisión o `no_match`, Gemini elige **solo entre una lista cerrada** del catálogo (esquema JSON con `enum`). Es una sugerencia: el ingeniero confirma.
- **Asistente contextual (`/chat`):** responde consultas del ingeniero sobre insumos, presupuesto, alertas y cambios usando únicamente el contexto estructurado del proyecto; sin `GEMINI_API_KEY` responde en modo determinista local.
- **Caché en disco:** la misma pregunta da la misma respuesta, sin red, en la demo.

## Confianza medible

- Vectorización: TF-IDF híbrido (n-gramas de caracteres + palabras), offline y determinista. Se puede cambiar por embeddings semánticos implementando el protocolo `Embedder`.
- `confidence = s1 × min(1, margen / τ_margen)`, con umbrales `τ_sim = 0.55`, `τ_margen = 0.10`, `τ_min = 0.30`.
- Con el set de ejemplo da 100 % de precisión en lo aceptado y 92 % de cobertura (50 descripciones). **Esa cifra no sirve para el jurado:** se recalcula con la pestaña *Descripciones reales* del libro del equipo (`GET /api/v1/classifier/evaluation`).

## Datos: qué es de ejemplo

| Archivo | Estado | Reemplazo |
| :--- | :--- | :--- |
| `data/apus_catalogo.sample.json` | **Ejemplo**: precios, cuantías y códigos no reales. | Libro del equipo → catálogo convertido. |
| `data/labeled_descriptions.sample.csv` | **Ejemplo** (50 líneas). | Pestaña *Descripciones reales*. |
| `samples/*` | Caso **sintético** coherente (JSON, DXF, libro lleno). | Exportación real de Revit y DXF de Erick. |

Supuestos del motor: las mermas están dentro de los insumos de cada APU (no se vuelven a aplicar sobre el metrado). Las cuantías de acero y los factores de excavación son supuestos declarados en cada partida fantasma.
