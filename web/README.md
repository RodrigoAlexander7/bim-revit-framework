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

## Pantallas

| Ruta | Para qué |
| :--- | :--- |
| `/` | Proyectos: crear (con id válido para Revit/AutoCAD) y abrir. |
| `/p/{id}` | **Resumen:** total, variación, alertas, impacto detectado, autoevaluación, informe ejecutivo (IA o plantilla) y visor. |
| `/p/{id}/auditoria` | Alertas por familia (duplicidades, desfases, fantasmas), clic → visor + resaltado en Revit/AutoCAD, líneas del Excel por confirmar con segunda opinión de IA, autoevaluación. |
| `/p/{id}/presupuesto` | Presupuesto trazable: partida → elementos → fórmula → APU. |
| `/p/{id}/cambios` | Budget Diff entre versiones, con informe y elementos cambiados en rojo. |
| `/p/{id}/escenarios` | Simulador what-if en vivo, escenarios del equipo y costo de no usar BIM. |
| `/p/{id}/contraste` | Tabla de contraste vs. control (S10/Excel) con tolerancia y supuestos. |
| `/p/{id}/modelo` | Visor 3D con capas, niveles e inspector de costo por elemento. |
| `/p/{id}/datos` | Libro del equipo, DXF por nivel (revisión previa), JSON (plan B), Excel preliminar y control. |

## Diseño

- **`src/lib/api/client.ts`** es el único lugar con rutas y manejo de errores. **`types.ts`** replica el contrato.
- **`ProjectStore`** (runes + contexto) guarda el estado del proyecto abierto y se recarga cuando el backend avisa `project_updated` por WebSocket (`live.ts`, con reconexión).
- **La web formatea pero no calcula montos:** todos los números vienen del motor.
- **Visor:** la geometría pura (`viewer/scene.ts`: ejes Z→Y, cajas, límites) está separada de three.js y tiene tests.
- **Sin CDN ni fuentes externas:** funciona sin internet en la demo.
