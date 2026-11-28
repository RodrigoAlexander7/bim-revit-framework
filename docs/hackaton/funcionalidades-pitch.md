# KipuBIM 5D — Catálogo de Funcionalidades para Pitch

> **Auditoría presupuestal, control de cambios 4D/5D y expediente técnico BIM + IA** — Desafío 3 · Hackathon BIM + IA UNSA 2026.  
> Conecta **Revit (3D)**, **AutoCAD (2D)**, **Excel / S10** y la **Norma Técnica de Metrados (R.D. N.° 073-2010/VIVIENDA)** en un flujo trazable donde **el motor determinista calcula** y **la IA verificada audita, clasifica, cita la norma y explica**, siempre bajo aprobación del ingeniero.

---

## 1. Propuesta de valor (en 30 segundos)

En obra, las adendas y sobrecostos nacen de cuatro brechas: planos 2D desfasados del modelo 3D, presupuestos en Excel con errores aritméticos, duplicidades o partidas omitidas (*encofrado, acero, tarrajeo*), cambios de diseño cuyo impacto económico se descubre semanas tarde, y compras desconectadas del avance real de obra.

**KipuBIM 5D** cierra esas brechas en un clic:
- Sincroniza directamente desde **Revit** y **AutoCAD** sin exportar IFC manualmente.
- Calcula un **presupuesto 5D determinista y 100 % trazable** (`Costo → Partida → APU con fuente → Fórmula → #ElementId`) con **Pie de Presupuesto oficial** (`Costo Directo + GG 10 % + Utilidad 8 % + IGV 18 % = Total`).
- Detecta automáticamente **5/5 errores críticos de auditoría** (duplicados, partidas sin código, unidades erróneas, precios unitarios atípicos y errores aritméticos `Metrado × PU ≠ Parcial`), además de desfases 2D/3D y partidas fantasma, resaltando el elemento exacto en 3D/2D en vivo.
- Organiza las compras por **fases constructivas (4D → 5D)** con **Gantt editable y Curva S**, evalúa **riesgos con Monte Carlo + BCRP en vivo + índices INEI**, responde con **RAG sobre la Norma Técnica R.D. 073-2010** y exporta el **Expediente Técnico oficial en Excel con fórmulas y PDF compilado en Typst**.

---

## 2. Mapa completo de funcionalidades

### A. Conectores nativos de 1 clic (Revit y AutoCAD)
- **Plugin Revit (2025 / 2026 / 2027, .NET 8):**
  - Pestaña propia **KipuBIM** en la cinta de Revit.
  - Vinculación segura del proyecto guardada dentro del `.rvt` (*Número de proyecto*) para evitar mezclar edificios por error.
  - **Sincronizar (solo lectura):** lee muros, columnas, losas, vigas, cimentaciones, puertas, ventanas e instalaciones por `BuiltInCategory` (independiente del idioma de Revit), sugiere versión (`v1`, `v2`…) y actualiza la Web App en vivo por WebSocket.
  - **Resaltado inverso en vivo (`ExternalEvent`):** al hacer clic en una alerta en la web, Revit selecciona, enfoca y pinta el elemento de rojo; incluye botón **Limpiar resaltado** reversible.
- **Plugin AutoCAD (2025 / 2026 / 2027, .NET 8):**
  - Pestaña **KipuBIM** y comandos `KIPUPROYECTO`, `KIPUREVISAR`, `KIPUSYNC`, `KIPURESALTAR`, `KIPUWEB`, `KIPUCONFIG`.
  - Validación automática de reglas del plano (`MUROS`, `COLUMNAS`, `LOSAS`, polilíneas cerradas en metros): si hay errores, **selecciona directamente las entidades con problemas en AutoCAD**.
  - Resaltado inverso desde la web hacia la entidad exacta por handle (`DXF-<handle>`), con ejecución segura en el hilo UI (`Dispatcher`).

### B. Motor determinista de Presupuesto 5D y Pie de Presupuesto Oficial
- **Cálculo exacto con `Decimal`:** la IA nunca suma ni multiplica; cada partida aplica fórmulas explícitas del catálogo de APUs sobre la geometría real del elemento.
- **Soporte dual de códigos normativos:** compatible con la codificación del **Desafío 3** (`EST-001`, `ARQ-001`, `SAN-001`, `ELE-001`) y con la **Norma Técnica de Metrados (`OE.x.x`)**.
- **Pie de Presupuesto configurable en vivo:** calcula `Costo Directo + Gastos Generales (10 %) + Utilidad (8 %) = Subtotal + IGV (18 %) = Presupuesto Total` (en el paquete oficial Desafío 3: CD V01 = **S/ 832,093.00** → Total = **S/ 1,158,606.29**).
- **Trazabilidad total por `#ElementId`:** cada línea muestra metrado, precio unitario, parcial, fórmula, fuente del APU y referencia normativa.
- **Inferencia automática de Partidas Fantasma:** calcula partidas no modeladas en 3D (encofrado, acero por cuantía, tarrajeo, etc.) con supuestos explícitos.
- **Elementos sin partida transparentes:** si un elemento no cumple ninguna regla, no se cobra a ciegas; se reporta explícitamente para decisión del ingeniero.

### C. Auditoría BIM + IA (5/5 errores oficiales) y Resaltado 3D/2D en vivo
- **Auditoría integral del Excel preliminar (incluso antes de subir el 3D):** detecta automáticamente los **5/5 tipos de error del Desafío 3** sobre `07_Presupuesto_con_Errores.xlsx`:
  1. **Cobro duplicado (`duplicate_charge`):** mismo `#ElementId` + partida (o misma descripción y metrado) cobrados más de una vez.
  2. **Partida sin código / ambigua (`classification_review`):** filas sin código oficial o con baja confianza semántica.
  3. **Unidad incompatible (`unit_mismatch`):** unidad declarada en Excel distinta a la del catálogo APU (ej. `m²` vs `m³` o `glb` vs `pto`).
  4. **Precio unitario atípico (`price_mismatch`):** desvío relevante del PU declarado respecto al catálogo oficial.
  5. **Error aritmético (`arithmetic_error`):** discrepancia entre `Metrado × PU` y el `Parcial` declarado en Excel.
- **Cruce 2D/3D y omisiones:** además compara AutoCAD vs. Revit y detecta partidas fantasma faltantes.
- **Visor 3D/2D integrado (`three.js`):** superpone el modelo 3D de Revit y los niveles 2D extruidos de AutoCAD, con cámara estable, botón **Centrar vista**, filtros por categoría/nivel/fase e inspector de costo por elemento.
- **Resaltado sincronizado:** clic en cualquier alerta enfoca el elemento en el visor web y lo resalta simultáneamente en Revit o AutoCAD.
- **Autoevaluación objetiva:** verifica automáticamente cuántos errores sembrados fueron detectados y si su impacto económico coincide.

### D. Fases Constructivas, Cronograma Gantt y Flujo de Caja / Curva S (4D → 5D)
- **Presupuesto por etapas reales de compra:** divide automáticamente la obra en 4 fases constructivas (`F1 Estructuras`, `F2 Albañilería y Vanos`, `F3 Instalaciones SAN/ELE`, `F4 Acabados y Pintura`), porque en obra no se compra todo el material el día 1.
- **Aislamiento 3D por fase:** hacer clic en una fase filtra sus partidas, lista los materiales a comprar y aísla únicamente los elementos de esa etapa en el visor 3D.
- **Gantt interactivo y editable:** permite ajustar semana de inicio y duración directamente desde la app (persistido en el proyecto) o cargar/descargar el cronograma en **Excel / CSV** (`cronograma_desafio3.xlsx`).
- **Flujo de Caja Semanal + Curva S:** genera en vivo el desembolso semanal y el acumulado (Curva S en SVG) para tesorería y gerencia.

### E. Budget Diff en vivo (`v1 → v2`)
- Al modificar el modelo en Revit (ej. ampliación de elementos o cambios arquitectónicos) y pulsar **Sincronizar**, la web se actualiza sola y muestra:
  - **Delta exacto en Soles y porcentaje** (`v1 → v2`; en Desafío 3: **S/ 832,093.00 → S/ 923,729.32**, `+11.01 %`).
  - Detalle de variación geométrica y económica por `#ElementId` y por código de partida.
  - Visualización de elementos agregados, modificados o eliminados en el visor 3D.
  - Informe ejecutivo redactado por IA con verificación numérica estricta.

### F. Riesgos Monte Carlo, Mercado en Vivo (BCRP + INEI) y What-If
- **Simulación Monte Carlo determinista (1,000 iteraciones, semilla fija):** modela la volatilidad de acero, concreto/cemento, acabados, mano de obra y tipo de cambio para calcular **`P50` (esperado), `P80` (contingencia recomendada), `P95` (escenario estrés)**, histograma de distribución y **gráfico Tornado** de sensibilidad por driver.
- **Datos de mercado en vivo con respaldo offline:**
  - **API oficial BCRPData (`PD04637PD`):** obtiene el tipo de cambio USD/PEN en vivo (sin clave privada) con fallback seguro si no hay internet.
  - **Índices regionales INEI (Áreas Geográficas):** ajusta costos por región (`Arequipa Área 6`, `Lima Área 2`, `Cusco Área 4`, `Trujillo Área 1`).
  - **Benchmarks referenciales de insumos** (dejando integraciones con marketplaces B2B como *Equip Construye* documentadas como siguiente fase comercial al no ofrecer API pública).
- **Simulador What-If e Ingeniería de Valor:** varía mano de obra, materiales o equipos, evalúa alternativas constructivas recalculando **costo, merma, horas-hombre y plazo**, mide el **Costo de no usar BIM** y contrasta contra **S10 / Excel**.
- **Plan de mitigación IA:** genera recomendaciones ejecutivas priorizadas a partir de los drivers reales del Tornado.

### G. Expediente Técnico Dual (Excel con fórmulas + PDF Typst)
- **Basado en la normativa peruana (`R.D. N.° 073-2010/VIVIENDA/VMCS-DNC`) y la estructura de costos gerenciales (`Plantilla_Costos_Presupuesto_BIM.xlsx`):**
  - **Excel `.xlsx` de 5 hojas con fórmulas vivas (`openpyxl`):**
    1. *Carátula y Pie de Presupuesto* (Costo Directo Variable, Gastos Generales, Utilidad, Contingencia P80, IGV, **Costos Hundidos / Inversión Total vs. Costo Relevante para Decidir**).
    2. *Presupuesto Detallado* por especialidad y partida.
    3. *Fases y Flujo de Caja* (Gantt + semanal).
    4. *Auditoría de Hallazgos* (con severidad e impacto en S/).
    5. *Análisis de Riesgos Monte Carlo* (`P50/P80/P95` y sensibilidad).
  - **PDF técnico profesional compilado con Typst (`.pdf` y fuente `.typ`):** documento listo para imprimir, firmar o sustentar ante el jurado en un clic.
  - **Exportaciones CSV** rápidas en Presupuesto y Contraste S10.

### H. RAG Normativo (R.D. N.° 073-2010) e IA Verificable (Human-in-the-Loop)
- **RAG sobre la Norma Técnica de Metrados (154 páginas → 470 fragmentos indexados):** extrae sección (`OE.x.x`), título y **número de página exacto** del PDF oficial (`NORMA TÉCNICA - METRADOS PARA OBRAS DE EDIFICACION.pdf`).
- **Asistente IA contextual con citas verificables:** el chat lateral responde sobre el proyecto usando los hechos del motor + fragmentos reales de la norma, mostrando citas desplegables con sección y página; incluye buscador normativo dedicado y **modo determinista local** si no hay conexión o clave de API.
- **Confianza medida, no inventada:** el clasificador de texto libre (Excel preliminar → código del catálogo) calcula similitud coseno y margen (`s1 - s2`) calibrado (`/classifier/evaluation`).
- **Segunda opinión con Gemini sobre lista cerrada (`enum`):** para filas dudosas o `no_match`, Gemini solo puede sugerir códigos existentes en el catálogo; el ingeniero siempre confirma.
- **Verificador numérico estricto:** cada cifra redactada por Gemini en reportes ejecutivos se contrasta contra los hechos del motor; si aparece una cifra no respaldada, se bloquea y se usa plantilla determinista.

### I. Vistas adaptadas por Rol y Centro de Datos Guiado
- **Selector de Rol en 1 clic (`Todos` · `Técnico` · `Costos` · `Gerencia`):** sin fricción de login para la demo; adapta navegación y foco visual según el perfil:
  - **Técnico (Arquitectos / Ingenieros):** Resumen 3D/2D, Auditoría, Cambios `v1 → v2`, Fases y Centro de Datos.
  - **Costos (Administrativo Presupuestal):** Presupuesto y Expediente, Auditoría 5/5, Fases/Compras, Contraste S10, Escenarios y Datos.
  - **Gerencia (Alta Dirección):** **Cabina Visual Ejecutiva dedicada** (semáforo de aprobación, inversión en S/ y USD con BCRP en vivo, **Donut interactivo** por fase/Pie, **Pareto 80/20** de partidas críticas, **Curva S de caja semanal**, **termómetro probabilístico Monte Carlo `P50/P80/P95`**, resumen IA verificado y descarga en 1 clic del Expediente PDF/Excel).
- **Centro de datos guiado y colaborativo (cero "cajas negras"):** flujo en 4 pasos (*1. Modelo 3D → 2. Plano DXF → 3. Excel preliminar → 4. Control S10*) más Catálogo global (Libro único en `.xlsx` con validador), estado persistente (`0/4` a `4/4`), visor modal **Ver** y botón **Descargar** para cada insumo.

---

## 3. Flujo End-to-End por actor

| Actor | Perfil en la App | Herramienta | Qué hace en KipuBIM 5D |
| :--- | :--- | :--- | :--- |
| **Modelador BIM** | `Técnico` | Revit (`KipuBIM → Sincronizar`) | Sincroniza `v1` y `v2` en 1 clic; visualiza en rojo los elementos observados desde la web. |
| **Arquitecto / CAD** | `Técnico` | AutoCAD (`KIPUSYNC`) | Valida capas/polilíneas y sube planos 2D por nivel; recibe resaltado en vivo de entidades con desfase. |
| **Ingeniero de Costos** | `Costos` | Excel / S10 + Web App | Mantiene APUs, audita los 5/5 errores del presupuesto preliminar, confirma partidas dudosas, contrasta S10 y descarga el Expediente Excel/PDF. |
| **Alta Gerencia / PM** | `Gerencia` | Web App + Asistente IA | Revisa Pie de Presupuesto, Curva S por fases, impacto `v1 → v2`, contingencia Monte Carlo `P80` con tipo de cambio BCRP y respaldo normativo. |

---

## 4. Diferenciadores clave para el jurado

| Criterio | Flujo tradicional / LLM genérico | KipuBIM 5D |
| :--- | :--- | :--- |
| **Cálculo económico** | Hojas sueltas o LLM que inventa/redondea cifras. | Motor determinista (`Decimal`) con Pie oficial y trazabilidad al `#ElementId` y APU. |
| **Auditoría de presupuestos** | Revisión manual lenta y propensa a omisiones. | Detección automática **5/5** (duplicados, sin código, unidad, PU atípico, aritmética) + 2D/3D. |
| **Gestión de compras y riesgo** | Presupuesto estático sin calendario ni incertidumbre. | **4D → 5D** por fases con Gantt + Curva S y **Monte Carlo (`P50/P80/P95`) + BCRP + INEI**. |
| **Respaldo normativo e IA** | Respuestas genéricas sin fuente ni control de cifras. | **RAG sobre R.D. 073-2010** con citas de página + verificador numérico que bloquea alucinaciones. |
| **Entregable final** | Reporte plano o captura de pantalla. | **Expediente Técnico Dual**: Excel de 5 hojas con fórmulas + **PDF compilado en Typst**. |
| **Integración BIM/CAD y Demo** | Exportación manual de IFC; falla si cae internet. | Plugins nativos Revit/AutoCAD con resaltado en vivo + 1 proceso local con fallback offline. |

---

## 5. Respaldo técnico (cifras verificadas en el repositorio)

- **Arquitectura limpia verificada automáticamente:** `interfaces → infrastructure → application → domain` (**39 pruebas** de regla de dependencias).
- **Cobertura de pruebas automatizadas:** **93 pruebas en backend** (`pytest`, `0` errores de `ruff`, incluyendo prueba integral Desafío 3 con **5/5 errores detectados**, fases, Monte Carlo, RAG de 470 chunks, Excel y PDF Typst), **9 pruebas + chequeo estricto de tipos en Web** (`0` errores, `0` warnings) y **32 pruebas en el núcleo compartido de plugins .NET**.
- **Paquete oficial Desafío 3 listo para demo:** 9 archivos generados y validados en `datos/desafio3/` (520 elementos, 34 APUs, V01/V02, DXF, cronograma, presupuesto con errores y control S10 con 0.00 % de desvío).
- **Despliegue de 1 comando:** `uv run kipubim-serve` levanta API, WebSocket y Web App compilada en un solo proceso local, sin dependencias de CDN externos.

> *Prototipo académico: los resultados son apoyo técnico al ingeniero y requieren verificación de un profesional competente; no constituyen diseño apto para ejecución.*
