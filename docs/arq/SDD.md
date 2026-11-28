# Documento de Diseño de Software (SDD) — KipuBIM 5D

| | |
| :--- | :--- |
| **Sistema** | KipuBIM 5D — auditoría presupuestal y control de cambios BIM 5D |
| **Versión del documento** | 1.0 (Full Day, 28 de noviembre de 2026) |
| **Estructura** | Inspirada en IEEE 1016 (vistas de contexto, composición, lógica, dependencias, interacción e interfaces) |
| **Diagramas** | Modelo C4 (niveles 1 a 3) y diagramas de secuencia en Mermaid |

---

## 1. Introducción

### 1.1 Propósito

Este documento describe **cómo está construido** KipuBIM 5D y **por qué**: sus partes, cómo se comunican, qué decisiones de diseño se tomaron y qué garantías da cada una. Sirve para tres públicos:

- **El equipo**, para ubicar dónde va cada cambio sin romper la arquitectura.
- **El jurado**, para verificar la solidez técnica y la trazabilidad de los números.
- **Quien continúe el proyecto** después de la hackathon.

### 1.2 Alcance

KipuBIM 5D recibe un edificio desde Revit (3D), AutoCAD (2D) o archivos (JSON, DXF, Excel), calcula su presupuesto con un **motor determinista** sobre APUs reales de Arequipa y lo **audita**. Las alertas se agrupan en tres familias: duplicidades, desfases 2D/3D y partidas fantasma. Además compara versiones (**Budget Diff**), simula escenarios (**ingeniería de valor**) y contrasta el resultado contra un presupuesto de control (S10/Excel).

**Fuera de alcance del MVP:**
- Lector IFC: el plan B es el JSON del contrato.
- Escritura inversa de parámetros en Revit.
- Usuarios, permisos y despliegue en la nube.

### 1.3 Definiciones

| Término | Significado |
| :--- | :--- |
| **APU** | Análisis de Precio Unitario: costo por unidad de una partida (mano de obra + materiales + equipos). |
| **Partida fantasma** | Partida que no se modela en 3D pero se deduce de lo modelado (encofrado, acero por cuantía, tarrajeo…). |
| **Contrato** | Esquema JSON único que comparten todos los conectores ([contrato-datos.md](./contrato-datos.md)). |
| **Libro del equipo** | Google Sheets único donde Civil, Arquitectura e Industrial cargan sus datos ([docs/equipo](../equipo/README.md)). |
| **Versión** | Una sincronización del modelo (`v1`, `v2`…). El Budget Diff compara dos versiones. |
| **Errores sembrados** | Errores puestos a propósito en el caso de prueba, con la respuesta esperada (autoevaluación). |

### 1.4 Referencias

- [Bases de la hackathon](../../bases/bases-hackathon-bim-ia-unsa-2026.pdf), en especial §IX (criterios de evaluación y condición de seguridad técnica).
- [contrato-datos.md](./contrato-datos.md), [arquitectura-modulos.md](./arquitectura-modulos.md), [guion-demo.md](../hackaton/guion-demo.md).

---

## 2. Requisitos que guían el diseño

### 2.1 Requisitos funcionales principales

| ID | Requisito | Dónde se cumple |
| :--- | :--- | :--- |
| RF-1 | Sincronizar el modelo desde Revit con 1 clic. | Plugin Revit → `POST /api/v1/sync` |
| RF-2 | Cargar planos 2D (desde AutoCAD con 1 clic o subiendo un DXF). | Plugin AutoCAD / Web → `POST /projects/{id}/cad` |
| RF-3 | Calcular el presupuesto trazable hasta el `ElementId`. | `domain/engine.py` |
| RF-4 | Detectar las 3 familias de alertas críticas. | `domain/audit.py` |
| RF-5 | Comparar versiones y explicar el cambio en soles. | `domain/diff.py` + informe IA |
| RF-6 | Resaltar en Revit/AutoCAD el elemento de una alerta. | WebSocket `/ws/{id}` + plugins |
| RF-7 | Simular escenarios (costo, merma, plazo) y estimar el costo de no usar BIM. | `domain/scenarios.py` |
| RF-8 | Contrastar contra un presupuesto de control. | `domain/diff.py::contrast_table` |
| RF-9 | Cargar los datos del equipo desde Google Sheets, validados. | `infrastructure/datos/` |
| RF-10 | Separar proyectos (un entorno por edificio). | `application/service.py` + `infrastructure/store.py` |

### 2.2 Atributos de calidad (en orden de prioridad)

| Atributo | Escenario medible | Táctica de diseño |
| :--- | :--- | :--- |
| **Exactitud y reproducibilidad** | El total en S/ es idéntico al recalcular desde las mismas entradas. | Motor determinista con `Decimal`; la IA nunca calcula. Se persisten las entradas, no los resultados. |
| **Trazabilidad** | Cada sol se explica: costo → partida → APU (fuente) → fórmula → `ElementId`. | `BudgetLine` lleva fórmula, fuente, supuesto y elemento. |
| **IA verificable** | Ninguna cifra publicada por la IA puede no existir en el motor. | Verificador de cifras y degradación a plantilla. |
| **Robustez en la demo** | Sin internet, sin clave de IA o sin Revit, la demo sigue. | Narrador «objeto nulo», caché de IA, plan B con JSON, persistencia en disco. |
| **Usabilidad para no programadores** | El equipo carga datos sin tocar JSON. | Libro único con listas desplegables y validador con mensajes en español. |
| **Mantenibilidad** | Cambiar Excel→Postgres o Gemini→otro modelo sin tocar el dominio. | Arquitectura limpia con puertos y adaptadores, verificada por un test. |

---

## 3. Vista de contexto — C4 nivel 1

Quién usa KipuBIM y con qué sistemas externos se relaciona.

```mermaid
C4Context
    title KipuBIM 5D — Contexto del sistema
    Person(ing, "Ingeniero de costos / proyectista", "Audita el presupuesto, revisa alertas y aprueba las clasificaciones dudosas.")
    Person(equipo, "Equipo técnico", "Civil, Arquitectura, Industrial: cargan APUs, escenarios y errores sembrados.")
    Person(gerencia, "Gerencia", "Lee el Budget Diff, los escenarios y el contraste.")

    System(kipu, "KipuBIM 5D", "Presupuesto determinista, auditoría BIM + IA, Budget Diff, escenarios y contraste.")

    System_Ext(revit, "Autodesk Revit 2025/2026", "Modelo 3D (BIM).")
    System_Ext(acad, "Autodesk AutoCAD 2025/2026", "Planos 2D (DWG/DXF).")
    System_Ext(sheets, "Google Sheets", "Libro de datos del equipo.")
    System_Ext(gemini, "Google Gemini", "Redacción de informes y segunda opinión (opcional).")

    Rel(ing, revit, "Modela y pulsa «Sincronizar»")
    Rel(ing, acad, "Dibuja y ejecuta KIPUSYNC")
    Rel(revit, kipu, "Modelo 3D (JSON) / recibe resaltados", "HTTP + WebSocket")
    Rel(acad, kipu, "Plano 2D (DXF) / recibe resaltados", "HTTP + WebSocket")
    Rel(ing, kipu, "Audita y aprueba", "Navegador")
    Rel(gerencia, kipu, "Consulta", "Navegador")
    Rel(equipo, sheets, "Llena su pestaña")
    Rel(sheets, kipu, "Se descarga como .xlsx y se sube", "HTTP")
    Rel(kipu, gemini, "Hechos ya calculados → texto", "HTTPS")
```

---

## 4. Vista de contenedores — C4 nivel 2

Las piezas que se ejecutan y cómo se hablan. En la demo todo corre en **una laptop**: un único proceso (`uv run kipubim-serve`) sirve la API, el WebSocket y la Web App.

```mermaid
C4Container
    title KipuBIM 5D — Contenedores
    Person(ing, "Ingeniero de costos")

    System_Boundary(kipu, "KipuBIM 5D") {
        Container(web, "Web App", "SvelteKit 2 · Svelte 5 · TypeScript · three.js", "Proyectos, auditoría, Budget Diff, escenarios, contraste, visor 3D, carga de datos.")
        Container(api, "API y motor", "Python 3.12 · FastAPI · Pydantic", "Casos de uso, motor determinista, auditoría, IA verificada. Sirve también la Web App compilada.")
        ContainerDb(store, "Almacén de proyectos", "Archivos JSON/XLSX en var/", "Entradas por proyecto (versiones, plano, Excel), datos del equipo, caché de IA.")
        Container(previt, "Plugin Revit", "C# · .NET 8 · WPF · Revit API", "Lee el modelo, sincroniza, resalta en vivo.")
        Container(pacad, "Plugin AutoCAD", "C# · .NET 8 · AutoCAD .NET API", "Exporta DXF, revisa reglas, sincroniza, resalta en vivo.")
    }
    System_Ext(gemini, "Google Gemini", "LLM")
    System_Ext(sheets, "Google Sheets", "Libro del equipo")

    Rel(ing, web, "Usa", "HTTPS")
    Rel(web, api, "REST /api/v1 y eventos en vivo", "JSON · WebSocket")
    Rel(previt, api, "POST /sync · WS /ws/{id}?client=revit", "JSON · WebSocket")
    Rel(pacad, api, "POST /cad · WS /ws/{id}?client=autocad", "multipart · WebSocket")
    Rel(api, store, "Lee y escribe entradas", "Sistema de archivos")
    Rel(api, gemini, "generateContent", "HTTPS")
    Rel(sheets, web, ".xlsx descargado y subido", "HTTP")
```

| Contenedor | Tecnología | Por qué esta tecnología |
| :--- | :--- | :--- |
| API y motor | FastAPI + Pydantic | El contrato tipado se valida solo; OpenAPI en `/docs`; `Decimal` exacto. |
| Web App | SvelteKit estático (SPA) | Interfaz reactiva con poco código; sin servidor de Node: el backend sirve el build. El visor 3D usa three.js, que no depende del framework. |
| Almacén | Archivos legibles | Cero instalación en la demo; se puede inspeccionar; se reemplaza por una base de datos implementando `ProjectRepository`. |
| Plugins | .NET 8 | Es el runtime de Revit 2025/2026 y AutoCAD 2025/2026. |

---

## 5. Vista de componentes — C4 nivel 3

### 5.1 Backend (arquitectura limpia)

```mermaid
C4Component
    title Backend — componentes por capa
    Container_Boundary(api, "API y motor (Python)") {
        Component(http, "interfaces.api", "FastAPI", "Raíz de composición: crea adaptadores, expone casos de uso, WebSocket Hub, sirve la SPA.")
        Component(cli, "interfaces.cli", "argparse", "kipubim-eval, kipubim-dxf, kipubim-serve.")

        Component(svc, "application.service", "KipuService", "Fachada de casos de uso: proyectos, sync, plano, Excel, auditoría, diff, escenarios, examen.")
        Component(nar, "application.narrative", "Narrator", "Política de IA: hechos → texto, verificación de cifras, segunda opinión acotada.")
        Component(ports, "application.ports", "Protocols", "ProjectRepository · BudgetReader · TextGenerator.")

        Component(engine, "domain.engine", "CostEngine", "Elemento → partida → fantasmas → BudgetLine trazable.")
        Component(audit, "domain.audit", "Auditor", "Duplicidades, desfases (Excel/3D, 2D/3D), fantasmas, revisión.")
        Component(diff, "domain.diff", "", "Budget Diff, contraste, resúmenes de plantilla.")
        Component(scen, "domain.scenarios", "", "What-if y costo de no usar BIM.")
        Component(clf, "domain.classifier", "PartidaClassifier", "TF-IDF híbrido con confianza medida y umbrales.")
        Component(exam, "domain.exam", "", "Cruza errores sembrados con alertas.")

        Component(store, "infrastructure.store", "FileProjectRepository", "Persistencia por proyecto.")
        Component(xlsx, "infrastructure.excel", "ExcelBudgetReader", "Lee presupuestos (S10/Excel/libro).")
        Component(dxf, "infrastructure.dxf", "ezdxf", "Plano DXF → contrato + revisor de reglas.")
        Component(gem, "infrastructure.gemini", "GeminiClient", "REST generateContent + caché en disco.")
        Component(datos, "infrastructure.datos", "openpyxl", "Libro del equipo: plantilla, validador, conversor.")
    }
    Rel(http, svc, "llama")
    Rel(http, nar, "llama")
    Rel(http, dxf, "usa")
    Rel(http, datos, "usa")
    Rel(svc, engine, "usa")
    Rel(svc, audit, "usa")
    Rel(svc, diff, "usa")
    Rel(svc, scen, "usa")
    Rel(svc, exam, "usa")
    Rel(svc, ports, "depende de")
    Rel(nar, ports, "depende de")
    Rel(store, ports, "implementa")
    Rel(xlsx, ports, "implementa")
    Rel(gem, ports, "implementa")
```

**Regla de dependencias:** `interfaces → infrastructure → application → domain`. Una capa interna nunca importa de una externa. El dominio y la aplicación tampoco pueden importar FastAPI, httpx, openpyxl, ezdxf ni pydantic-settings. **El test `tests/test_architecture.py` lo verifica en cada archivo**, así que la regla no depende de la buena memoria de nadie.

```mermaid
flowchart LR
    subgraph interfaces
        api["api.py · cli.py · serve.py"]
    end
    subgraph infrastructure
        infra["store.py · excel.py · dxf.py · gemini.py · datos/ · settings.py"]
    end
    subgraph application
        service["service.py · narrative.py"]
        ports["ports.py"]
    end
    subgraph domain
        dom["models · engine · audit · diff · scenarios · classifier · exam"]
    end
    interfaces --> infrastructure --> application --> domain
    infrastructure -. implementa .-> ports
```

### 5.2 Web App

```mermaid
C4Component
    title Web App — componentes
    Container_Boundary(web, "Web App (SvelteKit SPA)") {
        Component(routes, "routes/", "Páginas", "Proyectos y, por proyecto: Resumen, Auditoría, Presupuesto, Cambios, Escenarios, Contraste, Modelo 3D, Datos.")
        Component(store, "ProjectStore", "Svelte 5 runes + contexto", "Estado del proyecto abierto; se recarga con project_updated.")
        Component(client, "api/client.ts", "fetch tipado", "Único lugar con rutas y manejo de errores.")
        Component(live, "api/live.ts", "WebSocket", "Reconexión exponencial; estado visible.")
        Component(viewer, "viewer/", "three.js", "Cajas por bbox; geometría pura testeada (scene.ts).")
        Component(ui, "components/", "Svelte", "KPIs, alertas, confianza, texto IA, carga de archivos, mensajes del validador.")
    }
    Rel(routes, store, "lee/actualiza")
    Rel(routes, ui, "compone")
    Rel(routes, viewer, "muestra")
    Rel(store, client, "pide datos")
    Rel(store, live, "escucha eventos")
```

**Principio:** la web **formatea pero no calcula montos**. Todo número llega calculado por el motor. Incluso la variación por línea de un escenario (`delta_pen`) viene del backend.

### 5.3 Plugins

```mermaid
C4Component
    title Plugins — componentes
    Container_Boundary(core, "KipuBim.Connector (net8.0, cualquier SO)") {
        Component(contract, "Contract", "System.Text.Json", "Contrato snake_case idéntico al backend.")
        Component(httpc, "KipuApiClient", "HttpClient", "Errores en español; reporte DXF en 422.")
        Component(listener, "LiveListener", "ClientWebSocket", "Eventos de resaltado con reconexión.")
        Component(geom, "Extraction", "", "GeometryBuilder (pies→m, área lateral), Categories, CadIds.")
        Component(rules, "Projects/Settings", "", "Id de proyecto, siguiente versión, settings.json.")
    }
    Container_Boundary(ui, "KipuBim.Ui (WPF)") {
        Component(dialogs, "Dialogs", "MVVM", "Vincular proyecto, Configuración (estilo nativo).")
    }
    Container_Boundary(rv, "KipuBim.Revit") {
        Component(ribbon, "App", "IExternalApplication", "Pestaña KipuBIM.")
        Component(reader, "RevitModelReader", "Revit API", "Elementos por BuiltInCategory → contrato.")
        Component(hl, "HighlightHandler", "IExternalEventHandler", "Selecciona, enfoca y pinta en el hilo de Revit.")
        Component(cmds, "Commands", "IExternalCommand", "Sincronizar, resaltado, vincular, web, configuración.")
    }
    Container_Boundary(ac, "KipuBim.AutoCAD") {
        Component(acmd, "Commands", "CommandMethod", "KIPUSYNC, KIPUREVISAR, KIPUPROYECTO, KIPURESALTAR…")
        Component(alive, "Live", "ExecuteInApplicationContext", "Handle → entidad → selección + zoom.")
    }
    Rel(cmds, reader, "usa")
    Rel(reader, geom, "convierte con")
    Rel(cmds, httpc, "sincroniza con")
    Rel(cmds, dialogs, "muestra")
    Rel(hl, listener, "recibe de")
    Rel(acmd, httpc, "sube DXF con")
    Rel(alive, listener, "recibe de")
```

---

## 6. Patrones de diseño aplicados

| Patrón | Dónde | Para qué |
| :--- | :--- | :--- |
| **Arquitectura limpia / Puertos y adaptadores** | `application/ports.py` ↔ `infrastructure/*` | El dominio no sabe de archivos, Excel ni HTTP; los adaptadores se cambian sin tocarlo. |
| **Raíz de composición + inyección de dependencias** | `interfaces/api.py::build_service`, `create_app` | Un solo lugar arma el sistema; los tests arman otro con dobles. |
| **Fachada** | `KipuService` | La API y la CLI ven casos de uso, no el detalle del dominio. |
| **Repositorio** | `FileProjectRepository`, `FileTeamRepository` | Persistencia detrás de una interfaz. |
| **Estrategia** | `Embedder` (clasificador), `TextGenerator` (IA) | Se cambia TF-IDF por embeddings, o Gemini por otro LLM, sin cambiar a quien los usa. |
| **Objeto nulo** | `Narrator(None)` | Sin clave de IA no hay `if` dispersos: el narrador devuelve la plantilla. |
| **Observador / Publicación-suscripción** | `Hub` (WebSocket), `LiveListener`, `ProjectStore` | Sync en Revit → la web se actualiza; clic en la web → Revit resalta. |
| **Cola + comando diferido** | `HighlightHandler` (ExternalEvent), `ExecuteInApplicationContext` | La API de Revit/AutoCAD solo se usa desde su hilo principal. |
| **Fuente única de verdad** | `infrastructure/datos/formato.py`, contrato | Plantilla, validador y conversor salen de la misma definición; contrato idéntico en Python, TS y C#. |
| **Event sourcing liviano** | `store.py` | Se guardan entradas y se recalculan resultados: un número siempre se puede reproducir. |
| **MVVM** | `KipuBim.Ui`, `SyncViewModel` | Diálogos testeables y sin lógica en la vista. |
| **Plantilla (fallback)** | `diff_summary`, `audit_summary` | Texto determinista cuando la IA no está o no pasa la verificación. |

---

## 7. Vista de datos

### 7.1 Modelo de dominio

```mermaid
classDiagram
    class SyncPayload { project_id; version; source; elements[] }
    class Element { element_id; source_type; category; family_name; level; material; geometry; parameters }
    class APU { code; name; unit; unit_price_pen; components; waste_factor_pct; labor_hours_per_unit; quantity_formula; applies_to; ghost_dependencies[] }
    class GhostDependency { code; formula; condition; assumption }
    class ModelBudget { version; total_cost_pen; lines[]; unassigned[] }
    class BudgetLine { code; quantity; unit_price_pen; subtotal_pen; element_id; origin; formula; apu_source }
    class Alert { id; type; severity; element_ids; part_code; ai_confidence; requires_engineer_review; estimated_impact_pen }
    class BudgetDiff { from_version; to_version; delta_pen; element_changes[]; code_changes[] }
    class Scenario { kind; part_code; component; change_pct; alternative_code }
    SyncPayload "1" *-- "*" Element
    APU "1" *-- "*" GhostDependency
    ModelBudget "1" *-- "*" BudgetLine
    BudgetLine --> Element : element_id
    BudgetLine --> APU : code
    Alert --> Element : element_ids
    BudgetDiff --> ModelBudget : compara 2
    Scenario --> APU : part_code
```

### 7.2 Persistencia

```
backend/var/
  team/                       último libro del equipo y lo que se obtuvo de él
    libro.xlsx  catalog.json  team_data.json
  projects/<project_id>/
    project.json              nombre, fechas, orden de versiones, confirmaciones del ingeniero
    versions/<v>.json         payload tal como llegó
    cad.json                  plano 2D acumulado por nivel
    preliminary.xlsx          Excel preliminar original
    control.xlsx              presupuesto de control original
  ai_cache/                   respuestas de Gemini por hash (demo reproducible)
```

Se guardan **las entradas** y al arrancar todo se recalcula. Un cambio de catálogo (por ejemplo, Christian corrige un precio) actualiza todos los presupuestos, y cualquier número se puede reproducir desde sus fuentes. Las escrituras son atómicas (archivo temporal + `os.replace`).

### 7.3 Identidad

- **Proyecto:** `^[a-z0-9][a-z0-9-]{1,62}$`. Se guarda **dentro del archivo**: en Revit, en el Número de proyecto; en AutoCAD, en `DWGPROPS → KipuBIM_Proyecto`.
- **Elemento 3D:** `ElementId` de Revit. Se mantiene entre v1 y v2 si v2 se hace con «Guardar como»; por eso el Budget Diff compara elemento por elemento.
- **Elemento 2D:** `DXF-<handle>`. El handle del DXF exportado es el del DWG, y así AutoCAD encuentra la entidad exacta.

---

## 8. Vista dinámica — diagramas de secuencia

### 8.1 Sincronizar desde Revit (1 clic) y actualización en vivo de la web

```mermaid
sequenceDiagram
    autonumber
    actor Ing as Ingeniero
    participant R as Plugin Revit
    participant API as API (FastAPI)
    participant S as KipuService
    participant E as CostEngine + Auditor
    participant DB as Almacén (var/)
    participant W as Web App

    Ing->>R: Pulsa «Sincronizar»
    R->>R: ProjectLink.Get(doc) — Número de proyecto
    alt archivo sin vincular
        R->>API: GET /api/v1/projects
        R->>Ing: Diálogo «Vincular proyecto»
        Ing->>R: Elige o crea
        R->>R: Transacción: escribe Número de proyecto
    end
    R->>R: RevitModelReader.Read (solo lectura, pies → m)
    R->>API: GET /projects/{id} (versiones)
    R->>Ing: Ventana: N elementos por categoría, versión sugerida v2
    Ing->>R: Confirmar
    R->>API: POST /api/v1/sync (SyncPayload)
    API->>S: sync(payload)
    S->>E: build_budget(payload)
    E-->>S: ModelBudget (líneas trazables)
    S->>DB: save_version + save_meta
    API->>S: audit(project, v2)
    API-->>W: WS project_updated {version: v2}
    API-->>R: SyncResult (total, Δ, alertas)
    R->>Ing: Muestra total y variación
    W->>API: GET audit / budget / model
    W->>Ing: Panel actualizado sin recargar
```

### 8.2 Resaltado inverso: clic en una alerta → elemento en rojo en Revit

```mermaid
sequenceDiagram
    autonumber
    actor Ing as Ingeniero
    participant W as Web App
    participant API as API (Hub)
    participant L as LiveListener (hilo de fondo)
    participant H as HighlightHandler
    participant RV as Revit (hilo principal)

    Ing->>W: Clic en «Ver #3108»
    W->>W: Visor 3D: selecciona y enfoca
    W->>API: POST /projects/{id}/highlight {element_ids}
    API->>L: WS highlight_elements (solo clientes revit/autocad)
    API-->>W: delivered_to = 1
    L->>H: Enqueue(ids, color)
    L->>RV: ExternalEvent.Raise()
    RV->>H: Execute(UIApplication) cuando Revit está libre
    H->>RV: Transacción «KipuBIM: resaltar» (overrides rojos en la vista)
    H->>RV: Selection.SetElementIds + ShowElements
```

### 8.3 Plano desde AutoCAD (KIPUSYNC) con revisión de reglas

```mermaid
sequenceDiagram
    autonumber
    actor Er as Arquitecto (CAD)
    participant A as Plugin AutoCAD
    participant API as API
    participant X as Lector DXF (ezdxf)
    participant S as KipuService

    Er->>A: KIPUSYNC
    A->>Er: Nivel <Nivel 2>, cota <3.00>, altura <2.80> (línea de comandos)
    A->>A: Database.DxfOut(temp.dxf)
    A->>API: POST /projects/{id}/cad/check (DXF)
    API->>X: read_dxf → reporte
    API-->>A: DxfReport (errores, avisos, capas)
    alt hay errores
        A->>Er: [ERROR]… y selecciona las entidades con problemas
        Er->>A: ¿Cargar solo los válidos? Sí/No
    end
    A->>API: POST /projects/{id}/cad (strict)
    API->>X: read_dxf → SyncPayload cad_2d
    API->>S: add_cad (reemplaza solo ese nivel)
    API-->>A: elementos cargados
    A->>Er: Enlace a la auditoría 2D/3D
```

### 8.4 Carga del libro del equipo (Google Sheets → sistema)

```mermaid
sequenceDiagram
    autonumber
    actor Rod as Responsable técnico
    participant W as Web App
    participant API as API
    participant V as Validador
    participant C as Conversor
    participant T as FileTeamRepository
    participant S as KipuService

    Rod->>W: Sube el .xlsx descargado de Sheets
    W->>API: POST /api/v1/team-data?project_id=…
    API->>V: validar (encabezados, listas, códigos cruzados, unidades)
    alt hay errores
        API-->>W: 422 + reporte por pestaña y responsable
        W->>Rod: Mensajes en español para reenviar a cada persona
    else sin errores
        API->>C: catálogo, escenarios, KPIs, errores sembrados
        API->>T: guarda libro + catálogo + datos
        API->>S: apply_team_data → nuevo catálogo, recalcula todos los proyectos
        S->>S: carga pestañas Presupuesto control / preliminar
        API-->>W: resumen cargado + avisos
    end
```

### 8.5 Informe ejecutivo con IA verificada

```mermaid
sequenceDiagram
    autonumber
    participant W as Web App
    participant API as API
    participant N as Narrator
    participant G as GeminiClient
    participant Gm as Gemini

    W->>API: GET /projects/{id}/diff/report
    API->>N: diff_report(BudgetDiff)
    N->>N: diff_facts: cifras ya formateadas por el motor
    alt sin GEMINI_API_KEY
        N-->>API: plantilla determinista (source=template)
    else con clave
        N->>G: generate(system, HECHOS)
        G->>G: ¿está en caché? (hash del pedido)
        G->>Gm: POST models/{modelo}:generateContent
        Gm-->>G: texto
        G-->>N: texto
        N->>N: unverified_numbers(texto, hechos)
        alt alguna cifra no está en los hechos
            N-->>API: plantilla + nota «se descartó el texto de la IA»
        else todas verificadas
            N-->>API: texto IA (source=ai, verified=true)
        end
    end
    API-->>W: AIText con su procedencia visible
```

---

## 9. Interfaces

### 9.1 API REST (`/api/v1`, documentación interactiva en `/docs`)

| Método | Ruta | Uso |
| :--- | :--- | :--- |
| GET | `/health` | Estado, catálogo, datos del equipo, IA. |
| GET/POST | `/projects` | Listar / crear proyecto. |
| GET/DELETE | `/projects/{id}` | Resumen / borrar. |
| GET | `/projects/{id}/inputs` | Inventario persistido de insumos cargados (versiones 3D, niveles DXF, preliminar, control, catálogo). |
| GET | `/projects/{id}/files/{model\|cad\|preliminary\|control}` | Descarga de los archivos guardados en el proyecto. |
| POST | `/sync` | Payload del plugin Revit o JSON (plan B). |
| POST | `/projects/{id}/cad/check` | Revisar un DXF sin cargarlo. |
| POST | `/projects/{id}/cad` | Cargar un DXF por nivel (`strict` por defecto). |
| GET | `/projects/{id}/model`, `/cad` | Elementos 3D / 2D (visor). |
| POST/GET | `/projects/{id}/preliminary` | Excel preliminar clasificado. |
| POST | `/projects/{id}/preliminary/{row}/confirm` | El ingeniero confirma una clasificación. |
| POST | `/projects/{id}/preliminary/{row}/second-opinion` | Segunda opinión de IA (lista cerrada del catálogo). |
| POST | `/projects/{id}/preliminary/ai-assist` | Segunda opinión masiva de IA sobre filas pendientes. |
| POST/GET | `/projects/{id}/control` | Cargar / consultar presupuesto de control. |
| GET | `/projects/{id}/budget`, `/audit`, `/diff`, `/contrast` | Resultados del motor. |
| GET | `/projects/{id}/audit/report`, `/diff/report` | Informes (IA verificada o plantilla). |
| POST | `/projects/{id}/chat` | Asistente contextual del proyecto (Gemini verificado o determinista). |
| GET/POST | `/projects/{id}/scenarios`, `/scenarios/evaluate` | Escenarios del equipo / simulación. |
| GET | `/projects/{id}/no-bim` | Costo de no usar BIM. |
| GET | `/projects/{id}/exam` | Autoevaluación con errores sembrados. |
| POST | `/projects/{id}/highlight` | Pedir resaltado a los plugins. |
| GET | `/projects/{id}/clients` | Plugins y webs conectados. |
| POST/GET | `/team-data`, `/team-data/file` | Libro del equipo y descarga del `.xlsx`. |
| GET | `/classifier/evaluation` | Precisión y cobertura medidas del clasificador. |

### 9.2 Eventos en tiempo real (`WS /ws/{id}?client=revit|autocad|web`)

| Evento | Va a | Contenido |
| :--- | :--- | :--- |
| `highlight_elements` | plugins | `element_ids`, `color_rgb`, `zoom_to_fit` |
| `project_updated` | web | `version` (opcional) |
| `clients_changed` | web | — (la web vuelve a consultar `/clients`) |

---

## 10. Decisiones de diseño (resumen de ADR)

| # | Decisión | Alternativas | Motivo |
| :--- | :--- | :--- | :--- |
| ADR-1 | **La IA nunca calcula**; solo redacta con cifras verificadas y opina entre candidatas. | LLM que calcule o estime. | Las bases penalizan salidas «no sustentadas o no reproducibles». |
| ADR-2 | **Confianza medida** (TF-IDF: similitud × margen, umbrales calibrados) en lugar de confianza autodeclarada por el LLM. | Pedir al LLM un %. | Un % autodeclarado no es defendible ante el jurado; uno medido sí (`/classifier/evaluation`). |
| ADR-3 | **El proyecto se guarda en el archivo** (Revit: Número de proyecto; AutoCAD: DWGPROPS). | Selector en cada sync. | Evita el error más caro: mezclar dos edificios. |
| ADR-4 | **AutoCAD exporta DXF y usa el lector del backend.** | Reimplementar la lectura en C#. | Una sola implementación: la web y el plugin dan exactamente el mismo resultado. |
| ADR-5 | **Persistir entradas y recalcular.** | Guardar resultados. | Reproducibilidad, y un cambio de catálogo no deja datos viejos. |
| ADR-6 | **Un solo proceso** sirve API, WebSocket y web. | Servidores separados. | Demo con un único comando; menos puntos de falla. |
| ADR-7 | **Libro único de Google Sheets** con validador. | JSON o Excels sueltos. | El equipo no técnico trabaja en paralelo sin romper el formato. |
| ADR-8 | **Sin lector IFC.** | Usar IfcOpenShell. | El plan B (JSON del contrato) cubre la demo con menos riesgo. |
| ADR-9 | **SvelteKit estático** con three.js. | Next.js. | No hace falta un servidor de Node; three.js es independiente del framework. |
| ADR-10 | **APIs de Revit/AutoCAD solo para compilar** desde NuGet. | Referenciar DLL instaladas. | Compila en Linux/CI; en ejecución las provee el programa. |

---

## 11. Calidad y pruebas

| Nivel | Qué | Cantidad | Cómo correrlo |
| :--- | :--- | :--- | :--- |
| Arquitectura | Regla de dependencias por archivo | 34 casos | `cd backend && uv run pytest tests/test_architecture.py` |
| Unitarias backend | Motor, fórmulas, clasificador, DXF, escenarios, IA verificada, persistencia, libro del equipo (con ida y vuelta) | 43 | `cd backend && uv run pytest` |
| Integración backend | Flujo HTTP completo con mocks: libro → v1 → DXF → **7/7 errores sembrados detectados** → escenarios → contraste → v2; resaltado; insumos, descargas, ai-assist y chat | 10 | `tests/test_api_e2e.py`, `tests/test_api_flow.py`, `tests/test_inputs_and_chat.py` |
| Web | Formato, geometría del visor; chequeo de tipos | 9 + `svelte-check` | `cd web && pnpm test && pnpm check` |
| Plugins | Contrato idéntico al backend, geometría, cliente HTTP, ids | 32 | `dotnet test plugins/tests/KipuBim.Connector.Tests` |
| Estilo | ruff (Python), TreatWarningsAsErrors (C#) | — | `uv run ruff check src tests` |

Los mocks (`backend/samples/`) salen del **mismo edificio sintético** (`scripts/build_samples.py`): JSON v1/v2, plano DXF real, un DXF «mal dibujado» y el libro del equipo lleno. Por eso son coherentes entre sí.

---

## 12. Despliegue (demo del Full Day)

```mermaid
flowchart LR
    subgraph Laptop["Laptop Windows (demo)"]
        Revit["Revit 2025/2026<br/>+ plugin KipuBIM"]
        ACAD["AutoCAD 2025/2026<br/>+ plugin KipuBIM"]
        Server["uv run kipubim-serve<br/>API + WS + Web (:8000)"]
        Browser["Navegador<br/>http://localhost:8000"]
        Var[("backend/var")]
    end
    Proyector["Proyector"]
    Gemini["Gemini (opcional)"]
    Revit <--> Server
    ACAD <--> Server
    Browser <--> Server
    Server --- Var
    Server -. HTTPS .-> Gemini
    Browser --> Proyector
```

**Plan B:** si Revit falla, se cargan `v1.json` y `v2.json` en la pestaña **Datos**. Sin internet, la IA usa la caché o las plantillas. Si se reinicia el servidor, los proyectos siguen en `var/`.

---

## 13. Riesgos y límites de uso

- **Prototipo académico** (condición de seguridad técnica de las bases): los resultados apoyan al ingeniero y requieren la verificación de un profesional; no son diseño apto para ejecución.
- **El catálogo de ejemplo tiene precios no reales.** Las cifras ante el jurado deben salir del libro del equipo, con fuentes.
- **La confianza del clasificador** se mide con el set etiquetado. Con el set de ejemplo, la cifra no es válida; hay que cargar las *Descripciones reales*.
- **El visor web** dibuja cajas envolventes: sirve para ubicar elementos, no reemplaza a Revit.
- **Sin autenticación:** pensado para una red local de confianza durante la demo.
