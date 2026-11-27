# KipuBIM 5D — Documentación

**Plataforma de auditoría presupuestal y control de cambios BIM 5D** para el **Reto 3 (IA para la Gestión de Costos y Presupuestos)** de la Hackathon BIM + IA UNSA 2026.

Conecta **AutoCAD (2D)**, **Revit (3D)** y **presupuestos (Excel/S10)** con una **arquitectura híbrida sin fricción**: conectores de 1 clic dentro de Revit y AutoCAD, más carga web directa (DXF, JSON, Excel), todos sobre un **contrato JSON único**. Pensada para edificaciones multifamiliares y comerciales medianas en Arequipa.

## Problema que atiende

En el mercado peruano, la mayoría de proyectos aún se diseña en 2D (AutoCAD) por costumbre y menor costo inicial. Eso produce planos desconectados, metrados manuales imprecisos y alto riesgo de sobrecostos y adendas en obra. Migrar a mano de CAD a BIM es lento y costoso. Además, incluso con modelos BIM, los presupuestos automáticos omiten las partidas que no se modelan en 3D y no dejan trazabilidad cuando cambia el diseño.

## Arquitectura híbrida (4 etapas)

```mermaid
flowchart LR
    Revit["Plugin Revit (1 clic)<br/>Sync + Resaltado 3D"] -->|JSON + WS| In["1. Entrada unificada<br/>(contrato JSON único)"]
    CAD["Plugin AutoCAD (1 clic)<br/>o DXF por la web"] -->|DXF| In
    WebUp["Carga web (plan B)<br/>JSON · DXF · Excel"] --> In
    In --> Audit["2. Auditoría BIM + IA<br/>Duplicidades · Desfases 2D/3D · Partidas fantasma<br/>(% confianza medida + norma + revisión humana)"]
    Audit --> Engine["3. Motor determinista + Budget Diff<br/>Python + APUs de Arequipa (cero alucinaciones)<br/>v1 → v2"]
    Engine --> Dash["4. Decisión y contraste<br/>Escenarios (costo/merma/plazo) + costo de no usar BIM<br/>Contraste vs. Excel/S10"]
```

## Índice

| Documento | Contenido |
| :--- | :--- |
| **[arq/SDD.md](./arq/SDD.md)** | **Documento de diseño de software:** C4 (contexto, contenedores, componentes), capas, patrones, datos, secuencias, API, decisiones y pruebas. |
| [arq/contrato-datos.md](./arq/contrato-datos.md) | Esquemas JSON: extracción BIM/CAD, APUs, alertas, Budget Diff, eventos en vivo, proyectos y escenarios. |
| [arq/arquitectura-modulos.md](./arq/arquitectura-modulos.md) | Las 4 etapas y la priorización del MVP. |
| [equipo/README.md](./equipo/README.md) | Cómo intercambia datos el equipo (Google Sheets) y guías por persona. |
| [hackaton/equipo-y-roles.md](./hackaton/equipo-y-roles.md) | Roles de los 5 integrantes y qué defiende cada uno. |
| [hackaton/guion-demo.md](./hackaton/guion-demo.md) | Coreografía de la demo en vivo (4 minutos). |
| [backend/README.md](../backend/README.md) | Backend: capas, comandos y endpoints. |
| [web/README.md](../web/README.md) | Web App. |
| [plugins/README.md](../plugins/README.md) | Plugins de Revit y AutoCAD. |
| [Bases oficiales](../bases/bases-hackathon-bim-ia-unsa-2026.pdf) | Documento oficial de la Hackathon BIM + IA UNSA 2026. |
