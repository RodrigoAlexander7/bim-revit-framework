# KipuBIM 5D

**Plataforma de auditoría presupuestal y control de cambios BIM 5D** para el **Reto 3 (IA para la Gestión de Costos y Presupuestos)** de la Hackathon BIM + IA UNSA 2026.

Conecta **AutoCAD (2D)**, **Revit / `IFC` (3D)** y **presupuestos (`Excel`/S10)** mediante una **arquitectura híbrida sin fricción**: conectores ligeros de 1 clic dentro de Revit/AutoCAD más carga web directa (`DXF`/`IFC`/`Excel`), todos sobre un **contrato JSON único**. Diseñada para edificaciones multifamiliares y comerciales medianas en Arequipa.

## Problema que Atiende

En el mercado peruano, la mayoría de proyectos aún se diseña en 2D (AutoCAD) por costumbre y menor costo inicial, generando planos desconectados, metrados manuales imprecisos y alto riesgo de sobrecostos y adendas en obra. Migrar manualmente de CAD a BIM resulta lento y costoso, e incluso con modelos BIM existentes los presupuestos automáticos omiten partidas no modeladas en 3D y carecen de trazabilidad ante cambios de diseño.

## Arquitectura Híbrida (4 Etapas)

```mermaid
flowchart LR
    Revit["Plugin Revit (1 clic)<br/>Sync + Resaltado 3D"] -->|JSON + WS| In["1. Entrada Unificada<br/>(Contrato JSON único)"]
    CAD["Plugin AutoCAD (1 clic)<br/>o DXF Web"] -->|JSON / DXF| In
    WebUp["Carga Web (Fallback)<br/>DXF · IFC · Excel"] -->|Parser| In
    In --> Audit["2. Auditoría BIM + IA<br/>Duplicidades · Desfases 2D/3D · Partidas Fantasma<br/>(% Confianza + Norma + Revisión Humana)"]
    Audit --> Engine["3. Motor Determinista + Budget Diff<br/>Python + APUs Arequipa (Cero alucinaciones)<br/>Comparación v1 → v2"]
    Engine --> Dash["4. Decisión y Contraste<br/>Escenarios (Costo/Merma/Plazo) + ROI<br/>Tabla de Contraste vs. Excel / S10"]
```

## Alcance del MVP (Full Day — Sábado 28 de Noviembre)

- **Caso de prueba:** 1 edificación multifamiliar/comercial mediana en versiones `v1` y `v2` (con errores sembrados controlados).
- **Base de datos:** 30 a 40 partidas reales de Arequipa (estructuras y arquitectura básica) basadas en el Reglamento Nacional de Metrados.
- **Prioridad 1 (Core):** Backend + Contrato JSON único + Web App (visor 3D + 3 alertas + `Budget Diff` + escenarios + contraste Excel/S10) + **Plugin ligero de Revit (1 clic Sync + resaltado 3D)** + **Carga web `DXF`/`IFC`/`Excel`** como puerta universal y respaldo.
- **Prioridad 2 (Bonus):** Plugin ligero 1-clic en AutoCAD (si no, cubierto 100 % por el parser `DXF` web).

## Índice de Documentación

| Documento | Contenido |
| :--- | :--- |
| [arquitectura-modulos.md](./arquitectura-modulos.md) | Especificación técnica de las 4 etapas, arquitectura híbrida y hoja de ruta. |
| [contrato-datos.md](./contrato-datos.md) | Esquemas JSON (extracción BIM/CAD, APUs, alertas, `Budget Diff` y WebSocket de resaltado). |
| [equipo-y-roles.md](./equipo-y-roles.md) | División de responsabilidades de los 5 integrantes y defensa ante el jurado. |
| [guion-video-fase1.md](./guion-video-fase1.md) | Estructura, guion (≤ 2:50 min) y checklist de admisibilidad para el video de inscripción. |
| [guion-demo.md](./guion-demo.md) | Coreografía de la demostración en vivo (4 minutos) para el Full Day. |
| [Bases oficiales](../bases/bases-hackathon-bim-ia-unsa-2026.pdf) | Documento oficial de la Hackathon BIM + IA UNSA 2026. |
| [backend/README.md](../backend/README.md) | Backend Python: motor determinista, clasificador con confianza medible, auditoría, Budget Diff y API. |
