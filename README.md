# KipuBIM 5D

**Auditoría presupuestal y control de cambios BIM 5D** — Reto 3 de la Hackathon BIM + IA UNSA 2026.

KipuBIM conecta **Revit (3D)**, **AutoCAD (2D)** y los **presupuestos en Excel/S10**, y entrega:

1. **Presupuesto determinista y trazable:** cada sol se explica (costo → partida → APU con fuente → fórmula → `ElementId`). La IA nunca suma ni multiplica.
2. **Auditoría con las 3 alertas críticas:**
   - duplicidades;
   - desfases 2D/3D y de metrados;
   - partidas fantasma: lo que no se modela en 3D (encofrado, acero por cuantía, tarrajeo…).
3. **Budget Diff en vivo** (`v1 → v2`): al sincronizar desde Revit, la web se actualiza sola y muestra el delta exacto en soles.
4. **Resaltado inverso:** clic en una alerta en la web → el elemento se pinta de rojo en Revit o se selecciona en AutoCAD.
5. **Ingeniería de valor:** escenarios what-if (costo, merma, plazo), costo de no usar BIM y contraste contra S10/Excel.
6. **IA verificable:** la confianza de cada clasificación es *medida*; los informes de Gemini se publican solo si todas sus cifras coinciden con el motor; el ingeniero aprueba siempre.

## Estructura del repositorio

```
backend/     API + motor (Python, FastAPI) en arquitectura limpia: domain · application · infrastructure · interfaces
web/         Web App (SvelteKit + three.js), compilada y servida por el backend
plugins/     Plugins de Revit 2025/2026 y AutoCAD 2025/2026 (C#, .NET 8) + núcleo compartido con tests
datos/       Libro del equipo (plantilla para Google Sheets) y carpeta de entregas
docs/        SDD (C4 + secuencias), contrato de datos, guías del equipo, guion de la demo
bases/       Bases oficiales de la hackathon
```

## Levantar la demo

Requisitos: Python 3.11+ con [uv](https://docs.astral.sh/uv/), Node 20+ con pnpm, y opcionalmente .NET 8 SDK para los plugins.

1. Compilar la web (una vez):

```bash
cd web && pnpm install && pnpm build
```

2. Levantar el servidor (API + WebSocket + web en http://localhost:8000):

```bash
cd backend && uv sync && uv run kipubim-serve
```

3. *(Opcional)* Poner la clave de Gemini en `backend/.env` (`GEMINI_API_KEY=…`). Sin clave, todo funciona igual con informes de plantilla.

4. En la web: crear el proyecto → **Centro de datos** (flujo guiado en 4 pasos con estado persistente, vista previa y descargas) → subir el paquete oficial del Desafío 3 en `datos/desafio3/` (`kipubim_datos_desafio3.xlsx`, `v1_desafio3.json`, `plano_desafio3_n1.dxf`, `v2_desafio3.json`, `cronograma_desafio3.xlsx`) o los ejemplos de `backend/samples/`. Incluye **Vista por Rol** (`Todos` / `Técnico` / `Costos` / `Gerencia`), **Fases y Cronograma Gantt + Curva S**, **Riesgos Monte Carlo + BCRP + RAG de la Norma R.D. 073-2010**, **Asistente IA con citas normativas** y **Exportación dual de Expediente Técnico (Excel `.xlsx` + PDF compilado con Typst)**.

En Windows, con Revit o AutoCAD, instalar los plugins (ver [plugins/README.md](plugins/README.md)):

```powershell
powershell -ExecutionPolicy Bypass -File plugins\scripts\install-revit.ps1 -Revit 2025
```

## Calidad

| Parte | Pruebas | Comando |
| :--- | :--- | :--- |
| Backend | 93 (incluye 39 de la regla de arquitectura, flujo Desafío 3 completo, auditoría 5/5, Fases/Gantt, Riesgos Monte Carlo, RAG normativo y exportación Excel/Typst PDF) | `cd backend && uv run pytest` |
| Web | 9 + chequeo de tipos | `cd web && pnpm test && pnpm check` |
| Plugins | 32 (núcleo compartido) | `dotnet test plugins/tests/KipuBim.Connector.Tests` |

## Documentación

- **[Documento de diseño (SDD)](docs/arq/SDD.md):** C4 (contexto, contenedores, componentes), patrones, datos, diagramas de secuencia, API, decisiones y pruebas.
- [Contrato de datos](docs/arq/contrato-datos.md) · [Arquitectura por módulos](docs/arq/arquitectura-modulos.md)
- [Cómo carga datos el equipo (Google Sheets)](docs/equipo/README.md) y guías por persona
- [Guion de la demo](docs/hackaton/guion-demo.md) · [Equipo y roles](docs/hackaton/equipo-y-roles.md)
- [Backend](backend/README.md) · [Web](web/README.md) · [Plugins](plugins/README.md)

> Prototipo académico: los resultados son apoyo al ingeniero y requieren la verificación de un profesional competente; no constituyen diseño apto para ejecución (condición de seguridad técnica de las bases).
