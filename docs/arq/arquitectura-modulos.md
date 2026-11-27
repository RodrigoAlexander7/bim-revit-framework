# Arquitectura y Módulos — KipuBIM 5D

KipuBIM 5D sigue un flujo lineal auditable de **4 etapas** sobre una **arquitectura híbrida**: conectores nativos ligeros de 1 clic (para cero fricción del proyectista) más carga web universal (para presupuestos/gerencia y como respaldo operativo), todos normalizados a un único [contrato JSON](./contrato-datos.md).

---

## 1. Entrada Híbrida Estructurada (Puente CAD-a-BIM Ligero)

Dos puertas de entrada desacopladas alimentan el mismo backend:

- **Conectores nativos ligeros (1 clic — experiencia real en oficina):**
  - **Plugin Revit (C# .NET):** botón **"Sincronizar con KipuBIM"** que extrae directamente `ElementId`, geometría real, áreas de caras, volúmenes, niveles, materiales y relaciones de hospedaje (ej. ventana → muro) en JSON, y mantiene un canal WebSocket para resaltado inverso en 3D.
  - **Plugin AutoCAD (opcional / Bonus):** botón de 1 clic para extraer capas estándar (`MUROS`, `COLUMNAS`, `LOSAS`) directamente a JSON sin exportar `DXF` manualmente.
- **Carga Web directa (universal + fallback):**
  - Subida de planos `DXF` (capas estándar + altura de entrepiso configurable), modelo en JSON del contrato (plan B) y presupuesto preliminar en `Excel` para usuarios sin licencias CAD/BIM instaladas.

---

## 2. Auditoría BIM + IA con Trazabilidad Normativa

El sistema cruza automáticamente las cantidades del plano 2D (`DXF`/AutoCAD), el modelo 3D (`Revit`) y el presupuesto en `Excel` para detectar **3 tipos de alertas críticas**:

1. **Duplicidades:** elementos superpuestos en el mismo volumen o partidas/metrados cobrados más de una vez.
2. **Desfases 2D/3D:** diferencias de medidas, áreas o volúmenes entre el plano 2D, el modelo 3D y el presupuesto preliminar.
3. **Partidas Fantasma:** partidas constructivas dependientes que normalmente **no se modelan en 3D** (como encofrados, curado, tarrajeos, mermas o acero por cuantía) pero se infieren de columnas, losas y muros detectados, así como elementos dibujados en el plano o modelo que fueron omitidos en el presupuesto.

### Dónde la IA es imprescindible: mapeo del Excel preliminar
El texto más caótico del flujo no está en el modelo (Revit ya entrega categorías estructuradas), sino en el **presupuesto preliminar en `Excel`**: cada proyectista escribe las partidas a su manera (`"Conc. col. f'c 210"`, `"tarrajeo muros int."`, `"encof. vigas"`, abreviaturas, errores de tipeo, unidades mezcladas).

- La IA **mapea cada línea de texto libre del Excel a su código del Reglamento Nacional de Metrados** (`OE.2.x`, `OE.3.x`) y a su APU del catálogo.
- **La detección de omisiones Excel ↔ modelo depende de este mapeo:** solo cuando cada línea del Excel tiene código se puede afirmar "el modelo exige `OE.3.2.1` Tarrajeo (34.72 m²) y el Excel no lo tiene" o "el Excel cobra encofrado de columnas dos veces". Sin IA no hay cruce posible; por eso la IA no es decorativa, es el puente entre el presupuesto humano y el modelo.
- El mismo clasificador se reutiliza para **familias BIM y capas CAD mal nombradas** (`Muro_Gen_15cm_Final_v2` → `OE.3.1` Muros de albañilería).

### Confianza medible (no autodeclarada por el LLM)
El `%` de confianza **no es lo que un LLM dice de sí mismo**; sale de señales numéricas reproducibles:

1. **Similitud top-1 (`s1`):** similitud coseno entre el vector de la descripción normalizada y el vector de la partida candidata más cercana del catálogo (descripción oficial + sinónimos/abreviaturas cargados por Civil).
2. **Margen (`s1 − s2`):** diferencia contra la segunda mejor candidata. Un margen bajo significa ambigüedad (ej. *encofrado de columnas* vs. *encofrado de vigas*) aunque la similitud sea alta.
3. **Regla de decisión con umbrales explícitos:**
   - `s1 ≥ τ_sim` **y** `margen ≥ τ_margen` → clasificación aceptada automáticamente.
   - En cualquier otro caso → `requires_engineer_review = true` y se muestran las 3 mejores candidatas para que el ingeniero elija.
   - `s1 < τ_min` → "sin correspondencia" (posible partida fuera de catálogo).
4. **Umbrales calibrados, no inventados:** `τ_sim` y `τ_margen` se fijan midiendo sobre un **set de validación etiquetado por Civil** (descripciones reales de presupuestos de Arequipa con su código correcto). El script de evaluación reporta **precisión, cobertura y tasa de revisión** para cada par de umbrales.
5. **Respuesta ante el jurado a "¿de dónde sale el 94 %?":** *"Es un puntaje calculado con la similitud y el margen. Con nuestros umbrales, las clasificaciones que aceptamos solas acertaron el X % de las veces en N descripciones etiquetadas. Todo lo que queda por debajo pasa a revisión del ingeniero."* Cada alerta guarda esas señales en `ai_evidence` para reproducirla.

### Control humano y cero "cajas negras"
- Cada sugerencia muestra su **puntaje de confianza**, las señales que lo originan (`s1`, margen, candidatas), cita explícita a la norma y activa una **bandera de revisión profesional** (*human-in-the-loop*) cuando no supera los umbrales. La aprobación final siempre recae en el ingeniero.
- El LLM (opcional) solo **redacta** el informe ejecutivo a partir de cifras ya calculadas por el motor determinista; nunca produce números ni clasificaciones sin evidencia.

---

## 3. Motor Determinista de Costos y Budget Diff (`v1 → v2`)

- **Cálculo 100% determinista (cero alucinaciones):** la IA nunca suma ni multiplica. El backend en Python ejecuta fórmulas auditables sobre una base estructurada de **30–40 APUs reales de Arequipa** (estructuras y arquitectura básica: mano de obra, materiales, equipos y rendimientos).
- **Trazabilidad completa:**
  `Costo Total` → `Partida` → `APU (fuente y fecha)` → `Fórmula de metrado` → `ElementId / Capa CAD`.
- **Budget Diff (`v1 → v2`) + Resaltado Visual:** al sincronizar una nueva revisión (`v2`), el sistema identifica qué elementos cambiaron, calcula el delta exacto en Soles y redacta un informe ejecutivo con cada `ElementId` afectado. Al hacer clic en cualquier alerta o cambio en la Web App, el elemento se enfoca y resalta en rojo tanto en el **visor web 3D** como **en vivo dentro de Revit** vía WebSocket.

---

## 4. Decisión y Contraste Verificable

- **Simulador de escenarios e impacto económico:** evalúa sensibilidad ante variación de precios de insumos clave y alternativas constructivas (impacto en costo, merma y plazo/horas-hombre), estimando el ahorro frente a corregir errores como adendas en obra (*Costo de No Usar BIM*).
- **Tabla de contraste directa (`Excel / S10`):** compara los resultados de KipuBIM 5D contra un presupuesto manual de control, dejando registro auditable de supuestos, reglas aplicadas, fuentes y límites de uso (cumpliendo la condición de seguridad técnica de las bases).

---

## Priorización del MVP (Full Day) vs. Escalamiento

| Capacidad | Prioridad 1 — MVP Full Day | Prioridad 2 — Bonus / Post-Hackathon |
| :--- | :--- | :--- |
| **Revit** | Plugin ligero 1-clic (Sync JSON + Resaltado 3D vía WebSocket) + fallback JSON por la web. (Lector `IFC`: fuera del MVP, ver SDD ADR-8.) | Escritura inversa de parámetros optimizados al modelo Revit. |
| **AutoCAD** | Parser web de `DXF` con capas estándar + alturas configurables. | Plugin ligero 1-clic en AutoCAD (.NET / AutoLISP) + capas no estándar. |
| **Catálogo APUs** | 30–40 partidas reales de Arequipa (estructuras y arquitectura básica). | Catálogo completo por especialidades y actualización regional de precios. |
| **IA (clasificación)** | Mapeo Excel → código del Reglamento con similitud + margen, umbrales calibrados sobre set etiquetado y revisión humana. | Embeddings semánticos multilingües y reentrenamiento con las correcciones del ingeniero. |
| **Escenarios** | Sensibilidad de insumos, alternativas (costo/merma/plazo) y contraste S10/Excel. | Optimización multi-objetivo automatizada (programación lineal) y valorizaciones. |
