# KipuBIM 5D — Web App

SPA en **SvelteKit 2 + Svelte 5 + TypeScript**, con visor 3D en **three.js**. Se compila a archivos estáticos (`build/`) que sirve el mismo backend: en la demo, todo corre con un solo proceso.

## Desarrollo

Requisitos: Node 20+ y pnpm.

```bash
pnpm install
```

Con el backend corriendo en :8000 (`cd backend && uv run kipubim-serve`), Vite reenvía `/api`, `/ws` y `/health`:

```bash
pnpm dev
```

Compilar (el backend sirve `web/build` automáticamente):

```bash
pnpm build
```

Calidad:

```bash
pnpm check
```

```bash
pnpm test
```

## Pantallas y navegación

Dentro de cada proyecto la app presenta un **menú lateral petróleo oscuro** con **Selector de Vista por Perfil** (`Todos` · `Técnico` · `Costos` · `Gerencia`), agrupado en 3 bloques (*Entrada y Visor*, *Auditoría y Presupuesto*, *Control, Riesgos y Norma*), un widget inferior persistente con el avance de insumos (`0/4` a `4/4`) y el estado de conectores en vivo (`WS`, `Revit`, `AutoCAD`), además del **Asistente IA + Norma** deslizable (`AIChatDrawer.svelte`) con citas textuales de la R.D. N.° 073-2010/VIVIENDA.

| Ruta | Para qué |
| :--- | :--- |
| `/` | Proyectos: crear (con id válido para Revit/AutoCAD), ver avance de insumos, eliminar con confirmación y abrir. |
| `/p/{id}` | **Resumen ejecutivo:** presupuesto total con IGV, variación, alertas, impacto detectado, autoevaluación, informe ejecutivo (IA o plantilla) y visor. |
| `/p/{id}/datos` | **Centro de datos (flujo guiado Pasos 1 → 4):** estado persistido desde el servidor (`/inputs`), carga de modelo 3D (Revit/JSON), DXF por nivel, Excel preliminar, Control S10 y Libro del equipo; cada insumo permite **Ver** (`DataPreviewModal.svelte`) y **Descargar**. |
| `/p/{id}/auditoria` | Alertas por familia (incluyendo los 5 errores del Desafío 3: duplicado, sin código, unidad incorrecta, precio atípico y error aritmético, incluso antes de subir el 3D), resaltado en Revit/AutoCAD, revisión del Excel con catálogo completo y asistencia masiva con Gemini. |
| `/p/{id}/presupuesto` | Presupuesto trazable (`partida → elementos → fórmula → APU`), **Pie de Presupuesto** configurable (`CD + GG 10 % + Utilidad 8 % + IGV 18 %`), **Exportar Expediente (.xlsx)**, **Informe PDF (Typst)** y CSV. |
| `/p/{id}/fases` | **Fases y Cronograma (BIM 4D → 5D):** presupuesto por fase constructiva (`F1..F4`), aislamiento en el visor 3D, Gantt editable en vivo, carga/descarga Excel del cronograma y gráfico SVG de **Flujo de Caja / Curva S**. |
| `/p/{id}/cambios` | Budget Diff entre versiones, con informe y elementos cambiados en rojo. |
| `/p/{id}/escenarios` | Simulador what-if en vivo, escenarios del equipo y costo de no usar BIM. |
| `/p/{id}/riesgos` | **Riesgos y Norma:** simulación Monte Carlo determinista (`P50/P80/P95`, histograma y Tornado), tipo de cambio oficial **BCRP** + regiones INEI, dictamen IA de mitigación y buscador **RAG de la Norma Técnica de Metrados (R.D. 073-2010)**. |
| `/p/{id}/contraste` | Tabla de contraste vs. control (S10/Excel) con tolerancia, vista previa del control sin 3D y **Exportar CSV**. |
| `/p/{id}/modelo` | Visor 3D con capas, niveles, botón «Centrar vista» e inspector de costo por elemento. |

## Diseño

- **`src/lib/api/client.ts`** es el único lugar con rutas, URLs de descarga y manejo de errores. **`types.ts`** replica el contrato.
- **`ProjectStore`** (runes + contexto) guarda el estado del proyecto abierto (`summary`, `inputs`, `audit`, `budget`, `model`, `cad`, estado de IA) y se recarga cuando el backend avisa `project_updated` por WebSocket (`live.ts`, con reconexión).
- **`Icon.svelte`** provee iconos SVG consistentes sin dependencias ni CDN externos.
- **La web formatea pero no calcula montos:** todos los números vienen del motor.
- **Visor:** la geometría pura (`viewer/scene.ts`: ejes Z→Y, cajas, límites) está separada de three.js y tiene tests.
- **Sin CDN ni fuentes externas:** funciona sin internet en la demo.
