# Guion de Demo en Vivo — Full Day (4 Minutos)

Secuencia recomendada para la sustentación final del **sábado 28 de noviembre** en JAKU Emprende UNSA, combinando el impacto en vivo del **conector 1-clic en Revit** con la seguridad del **fallback web**.

## Secuencia

| Tiempo | Bloque | Acción en Vivo en KipuBIM 5D | Resultado Demostrable |
| :--- | :--- | :--- | :--- |
| **0:00 – 0:35** | **1. Disparo 1-clic (`v1`)** | Con el modelo real abierto en Revit, pulsar **"Sincronizar con KipuBIM"** (y cargar el plano `DXF` + `Excel` preliminar en la Web App). | En segundos el presupuesto auditado aparece en la Web App sin exportar `IFC` manualmente. |
| **0:35 – 1:35** | **2. Auditoría BIM + IA + Resaltado 3D** | Revisar las 3 alertas críticas y hacer clic en una alerta desde la Web App. Mostrar una clasificación con baja confianza. | Se evidencian **duplicidad**, **desfase 2D/3D** y **Partidas Fantasma** (encofrado/tarrajeo). **Revit enfoca y pinta en rojo el elemento en 3D** vía WebSocket; cada ítem exhibe `% de confianza`, cita normativa y aprobación del ingeniero. |
| **1:35 – 2:35** | **3. Budget Diff en vivo (`v1 → v2`)** | En Revit, extender un muro / modificar un vano delante del jurado y pulsar **"Sync v2"**. | La Web App calcula el delta exacto en Soles (motor determinista) y muestra el informe ejecutivo de IA con cada `ElementId` afectado. |
| **2:35 – 3:35** | **4. Escenarios + Contraste S10/Excel** | Simular escenarios (sensibilidad de insumos y alternativas en costo, merma y plazo) y abrir la tabla de contraste. | Se muestra el ahorro estimado frente a adendas en obra y la coincidencia exacta contra el presupuesto manual de control (`Excel / S10`), con supuestos y fuentes explícitas. |

> **Margen (3:35 – 4:00):** Cierre ejecutivo y transición a preguntas del jurado.
> **Plan B (Fallback sin estrés):** si hubiera cualquier inconveniente con Revit o el proyector, toda la demo corre igual cargando `v1.json`/`v2.json` + `DXF` + `Excel` directo en la Web App y usando el visor web 3D.

## Insumos Requeridos para la Demo (Caso de Prueba)

- **Edificación multifamiliar/comercial mediana (`v1` y `v2`):**
  - Modelo Revit `v1` (y respaldo JSON/`IFC`) con errores sembrados: 1 elemento duplicado, 1 familia mal nombrada y elementos sin partidas dependientes en el Excel.
  - Cambio ensayado en vivo (`v1 → v2`): extensión de muro + modificación de vano (más respaldo `v2.json`).
- **Plano `DXF`** con capas estándar (`MUROS`, `COLUMNAS`, `LOSAS`) y un desfase controlado respecto al modelo 3D.
- **Presupuesto preliminar `Excel`** con omisiones controladas.
- **Base `apus_arequipa.json` (30–40 partidas reales)** + **presupuesto manual de control (`Excel / S10`)**.
- **Set de validación etiquetado (`labeled_descriptions.csv`):** descripciones reales de partidas (con abreviaturas y errores de tipeo) y su código correcto, preparado por Civil. Con él se calibran los umbrales y se obtiene la cifra de precisión que se cita en la demo.

## Preguntas del Jurado — Respuestas Preparadas

- **"¿De dónde sale el 94 % de confianza?"** → No lo inventa un LLM. Se calcula con la similitud de la descripción con la partida del catálogo (`s1`) y con el margen frente a la segunda opción (`s1 − s2`). Los umbrales se calibraron sobre N descripciones etiquetadas: lo que se acepta solo tuvo X % de precisión, y lo demás pasa a revisión del ingeniero. Mostrar en pantalla el panel de evidencia de la alerta (candidatas y señales).
- **"¿Qué hace realmente la IA?"** → Mapea el texto libre del Excel preliminar a códigos del Reglamento. Sin ese mapeo no se puede cruzar el Excel con el modelo para detectar omisiones y duplicidades. Los cálculos los hace el motor determinista.
