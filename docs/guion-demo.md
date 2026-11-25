# Guion de Demo en Vivo (4 Minutos)

Secuencia recomendada para la sustentación final, priorizando demostración en vivo sobre diapositivas extensas.

## Secuencia

| Tiempo | Bloque | Acción en Vivo | Resultado Esperado |
| :--- | :--- | :--- | :--- |
| **0:00 – 0:30** | **1. Disparo inicial** | Abrir modelo real en Revit + plano `DXF` de AutoCAD y pulsar **"Auditar y Presupuestar"** en el plugin. | El presupuesto estructurado aparece en segundos en la Web App. |
| **0:30 – 1:30** | **2. Golpe de auditoría** | Revisar las alertas rojas detectadas y hacer clic en una alerta desde la Web App. | Se muestran: 1 losa duplicada, 1 discrepancia CAD vs. Revit y 4 *partidas fantasma* (encofrados/tarrajeos). Revit enfoca y pinta en rojo el elemento en 3D. |
| **1:30 – 2:30** | **3. "Git de Presupuestos"** | En Revit, eliminar una ventana, extender un muro y pulsar **"Sync v2"**. | La Web App muestra el diff exacto en Soles y el informe ejecutivo generado por IA con cada `ElementId` afectado. |
| **2:30 – 3:30** | **4. Ingeniería de Valor + Contraste** | Solicitar al optimizador una reducción del 8% en el presupuesto y mostrar la tabla de contraste. | Se presentan 3 escenarios con KPIs (costo, merma, plazo) y se valida la coincidencia del motor contra un metrado manual de control (S10/Excel). |

> **Nota:** Los últimos 30 segundos quedan de margen para cierre y transición a preguntas del jurado.

## Insumos Requeridos para la Demo

- **Modelo Revit (`v1`)** con errores sembrados:
  - Elemento duplicado (ej. losa o muro superpuesto).
  - Familia genérica mal nombrada para validar clasificación semántica.
  - Elementos sin partidas dependientes modeladas (disparador de *partidas fantasma*).
- **Plano CAD (`DXF`)** con desfase controlado de área/medida respecto al modelo 3D.
- **Presupuesto de control (S10/Excel)** para la tabla de contraste técnico.
- **Cambio ensayado (`v1 → v2`):** eliminación de ventana + extensión de muro.
