# Arquitectura y Módulos — KipuBIM 5D

KipuBIM 5D sigue un flujo lineal auditable de **4 etapas** sobre una **arquitectura híbrida**: conectores nativos ligeros de 1 clic (para cero fricción del proyectista) más carga web universal (para presupuestos/gerencia y como respaldo operativo), todos normalizados a un único [contrato JSON](./contrato-datos.md).

---

## 1. Entrada Híbrida Estructurada (Puente CAD-a-BIM Ligero)

Dos puertas de entrada desacopladas alimentan el mismo backend:

- **Conectores nativos ligeros (1 clic — experiencia real en oficina):**
  - **Plugin Revit (C# .NET):** botón **"Sincronizar con KipuBIM"** que extrae directamente `ElementId`, geometría real, áreas de caras, volúmenes, niveles, materiales y relaciones de hospedaje (ej. ventana → muro) en JSON, y mantiene un canal WebSocket para resaltado inverso en 3D.
  - **Plugin AutoCAD (opcional / Bonus):** botón de 1 clic para extraer capas estándar (`MUROS`, `COLUMNAS`, `LOSAS`) directamente a JSON sin exportar `DXF` manualmente.
- **Carga Web directa (universal + fallback):**
  - Subida de planos `DXF` (capas estándar + altura de entrepiso configurable), modelo `IFC`/JSON y presupuesto preliminar en `Excel` para usuarios sin licencias CAD/BIM instaladas.

---

## 2. Auditoría BIM + IA con Trazabilidad Normativa

El sistema cruza automáticamente las cantidades del plano 2D (`DXF`/AutoCAD), el modelo 3D (`Revit`/`IFC`) y el presupuesto en `Excel` para detectar **3 tipos de alertas críticas**:

1. **Duplicidades:** elementos superpuestos en el mismo volumen o partidas/metrados cobrados más de una vez.
2. **Desfases 2D/3D:** diferencias de medidas, áreas o volúmenes entre el plano 2D, el modelo 3D y el presupuesto preliminar.
3. **Partidas Fantasma:** partidas constructivas dependientes que normalmente **no se modelan en 3D** (como encofrados, curado, tarrajeos, mermas o acero por cuantía) pero se infieren de columnas, losas y muros detectados, así como elementos dibujados en el plano o modelo que fueron omitidos en el presupuesto.

### Control humano y cero "cajas negras"
- La IA (embeddings/RAG sobre el Reglamento Nacional de Metrados del Perú) clasifica capas CAD o familias BIM mal nombradas hacia su código oficial (`OE.2`, `OE.3`, etc.).
- Cada sugerencia muestra su **nivel de confianza (%)**, cita explícita a la norma y activa una **bandera de revisión profesional** (*human-in-the-loop*) cuando la confianza es baja. La aprobación final siempre recae en el ingeniero.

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
| **Revit** | Plugin ligero 1-clic (Sync JSON + Resaltado 3D vía WebSocket) + fallback `IFC`/JSON web. | Escritura inversa de parámetros optimizados al modelo Revit. |
| **AutoCAD** | Parser web de `DXF` con capas estándar + alturas configurables. | Plugin ligero 1-clic en AutoCAD (.NET / AutoLISP) + capas no estándar. |
| **Catálogo APUs** | 30–40 partidas reales de Arequipa (estructuras y arquitectura básica). | Catálogo completo por especialidades y actualización regional de precios. |
| **Escenarios** | Sensibilidad de insumos, alternativas (costo/merma/plazo) y contraste S10/Excel. | Optimización multi-objetivo automatizada (programación lineal) y valorizaciones. |
