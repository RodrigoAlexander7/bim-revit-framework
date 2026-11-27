# Guía — Gabriela (Ing. Industrial)

**Dónde trabajas:** el Google Sheets "KipuBIM — Datos del proyecto", en las pestañas **naranjas**: `Escenarios`, `KPIs` y `Costo de no usar BIM`.

## Cómo encaja tu trabajo

El motor toma los precios de la pestaña `APUs` de Christian y les aplica **tus escenarios**. Por eso cada escenario apunta a un **código de partida**: así el sistema sabe exactamente qué precio cambiar. Esos códigos los eliges de una lista que lee la pestaña `APUs` en vivo. Si la lista está vacía, es que Christian todavía no cargó sus partidas.

## Qué llenar

1. **`Escenarios`.** Con 3 o 4 basta para la demo. Hay dos tipos:
   - **Variación de precio:** eliges la partida (o `TODAS`, la primera opción de la lista), qué parte del precio cambia (mano de obra, materiales, equipos o el precio completo) y cuánto (`+15` si sube 15 %, `-10` si baja 10 %).
   - **Alternativa constructiva:** reemplazar una partida por otra (por ejemplo, otro tipo de ladrillo). **La partida alternativa tiene que estar en `APUs` con su precio**; si no está, pídele a Christian que la agregue.
2. **`KPIs`.** Los indicadores del dashboard, con su cálculo explicado en palabras.
3. **`Costo de no usar BIM`.** Cada supuesto en una fila: un valor, su unidad y su fuente.

## La regla más importante: supuesto + fuente

Las bases dicen que se valora tener "supuestos explícitos, fuentes de información y advertencias", y que las salidas "no sustentadas" bajan la nota. Por eso **Supuesto** y **Fuente** son obligatorios en cada fila. Si un dato es una estimación del equipo, escríbelo así ("estimación del equipo") en lugar de dejarlo vacío.

## Cómo sabes si está bien

Avisa a Rodrigo cuando termines. Él descarga la hoja, corre el validador y te pasa tus mensajes (❌ corregir, ⚠️ revisar).
