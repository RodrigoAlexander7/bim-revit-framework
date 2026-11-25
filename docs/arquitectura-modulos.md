# Arquitectura de Módulos

El ecosistema se organiza en 4 módulos integrados que cubren extracción BIM/CAD, auditoría semántica, cálculo determinista y optimización de valor.

---

## 1. Puente Nativo Bidireccional (Revit + CAD 2D ↔ Web)

- **Extractor Revit (Plugin C# .NET):** extrae el grafo del modelo (`ElementId`, geometría real, áreas de caras, volúmenes, niveles, materiales y relaciones de hospedaje como ventana → muro) y lo envía al backend vía API/WebSocket.
- **Auditor Cruzado 2D vs. 3D:** ingesta planos `DXF/DWG` (planta arquitectónica o cimentación) y los compara contra la proyección en planta del modelo Revit, disparando alertas ante discrepancias geométricas o de área.
- **Sincronización visual inversa:** al seleccionar una partida, alerta o sobrecosto en la Web App, el plugin recibe el `ElementId` por WebSocket, ejecuta *zoom-to-fit* en Revit y resalta el elemento en rojo en 3D.

---

## 2. Clasificador Semántico + Detector de "Partidas Fantasma"

- **Mapeo al Reglamento de Metrados:** un agente de IA con embeddings/RAG sobre la norma técnica peruana de metrados y el catálogo de partidas clasifica familias genéricas o mal nombradas (ej. `Muro_Gen_15cm_Final_v2`) a su código oficial (`OE.2`, `OE.3`, etc.) con nivel de confianza y justificación explícita.
- **Inferencia de Partidas Fantasma (Motor Híbrido):** combina reglas constructivas e IA para detectar omisiones no modeladas en 3D:
  - *Columna de concreto* → infiere encofrado/desencofrado (área lateral exacta), acero estimado por cuantía (si no está modelado) y curado.
  - *Muro de albañilería* → verifica tarrajeo en ambas caras, derrames y pintura; alerta si faltan.
  - Otras omisiones típicas: andamios, mermas y eliminación de material excedente.
- **Duplicidades e intersecciones:** identifica elementos superpuestos en el mismo volumen (ej. losas o muros duplicados) para evitar doble metrado.

---

## 3. Motor Determinista de APUs + "Git de Presupuestos"

- **Cálculo 100% determinista (cero alucinaciones):** la IA nunca suma ni multiplica. El backend en Python ejecuta fórmulas auditables sobre la base estructurada de APUs (mano de obra, materiales, equipos y rendimientos).
- **Trazabilidad completa:**
  `Costo Total` → `Partida` → `APU (fuente y fecha)` → `Fórmula de metrado` → `ElementId` exacto.
- **Control de versiones (`Budget Diff`):** cada sincronización desde Revit genera un commit presupuestal (`v1`, `v2`, `v3`). El sistema calcula el delta exacto en Soles y un agente de IA redacta el informe ejecutivo de variación indicando los `ElementId` y partidas impactadas.

---

## 4. Optimizador de Ingeniería de Valor (Escenarios Multi-Objetivo)

- **Simulador "What-If" con restricciones reales:** permite fijar metas (ej. reducir el costo directo en 10% sin alterar estructura ni estándar térmico/acústico).
- **Motor de optimización:** usa programación lineal o búsqueda heurística sobre el catálogo de APUs alternativos para generar 3 escenarios comparables (**Económico**, **Balanceado**, **Rápido**) con:
  - Costo total y ahorro en Soles.
  - Porcentaje de desperdicio (mermas).
  - Impacto en plazo de ejecución (horas-hombre).
  - Advertencias técnicas.
- **Aplicación inversa al BIM:** al aprobar un escenario en la Web App, los nuevos materiales y especificaciones pueden escribirse de vuelta como parámetros en el modelo de Revit.
