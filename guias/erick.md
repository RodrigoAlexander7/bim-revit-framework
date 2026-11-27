# Guía — Erick (Arquitectura, plano DXF)

**Tus entregas:** el plano `DXF` (uno por nivel: `planta_nivel1.dxf`, `planta_nivel2.dxf`) y la pestaña **verde** `Errores sembrados` del Google Sheets "KipuBIM — Datos del proyecto".

## Reglas del DXF (y por qué)

El programa no "ve" el plano como una persona: lee **capas** y **formas cerradas**. Todo lo que no cumpla estas reglas lo ignora en silencio.

| Regla | Por qué |
| :--- | :--- |
| **Capas con nombre exacto:** `MUROS`, `COLUMNAS`, `LOSAS` (mayúsculas, sin espacios). | Es así como sabe qué es cada cosa. "Muros" o "A-MUROS" no se reconocen. |
| **Cada elemento es una polilínea cerrada** con su contorno en planta. Un muro es un rectángulo largo × espesor, no dos líneas sueltas. | Con una forma cerrada se calcula el área y la longitud. Dos líneas sueltas no forman nada medible. |
| **Un tramo recto de muro por polilínea.** Un muro en L son dos polilíneas. | Así cada tramo se empareja con su muro de Revit. |
| **Sin bloques en esas capas** (explótalos) y sin sombreados. | Un bloque es una "caja cerrada" que el lector no abre. |
| **Dibujo en metros:** 1 unidad = 1 m. | Las alturas de entrepiso se configuran en metros. |
| **El (0,0) en la intersección de los ejes A y 1, sin rotación**, igual que el modelo de María. | El cruce 2D/3D superpone plano y modelo por coordenadas. Con distinto origen, todo sale como desfase. |
| Cotas, textos y ejes pueden ir en **cualquier otra capa**. | Esas capas no se leen. |
| **Guardar como DXF** (AutoCAD 2013 o posterior). | Es el formato que lee la web. |

## Pestaña `Errores sembrados`

Es **el examen con sus respuestas**: cada error que se siembra a propósito, junto con lo que el sistema debería detectar. Rodrigo convierte cada fila en una prueba automática, así que si el sistema no encuentra un error de tu tabla, nos enteramos antes de la demo y no frente al jurado.

1. La columna "Partida relacionada" es una lista con los códigos de la pestaña `APUs` de Christian. Si está vacía, es que Christian todavía no los cargó.
2. Anota **3 a 5 errores**, uno por fila. Por ejemplo:
   - un **desfase 2D/3D** en tu plano (un muro 20 cm más largo que en Revit);
   - el **duplicado** y el **tipo mal nombrado** que siembra María (pídele sus `ElementId`);
   - **omisiones** en el presupuesto preliminar (partidas fantasma no incluidas).
3. En "Qué debe detectar el sistema", escribe la alerta con su número (por ejemplo, "desfase de 0.20 m en el muro del eje B").
4. Calcula el impacto en S/ junto con Christian.

## Cómo entregar

Envía a Rodrigo los DXF y avísale cuando la pestaña esté lista. Él corre el validador y te pasa las correcciones.
