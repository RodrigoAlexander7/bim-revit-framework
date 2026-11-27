# Guía — Christian (Ing. Civil)

**Dónde trabajas:** el Google Sheets "KipuBIM — Datos del proyecto", en las pestañas **azules**: `APUs`, `Fantasmas`, `Mapeo`, `Descripciones reales` y `Presupuesto control`.
**Para cuándo:** viernes, antes del punto de control del final del día. `APUs` cuanto antes.

## Por qué tu pestaña `APUs` va primero

Todo el sistema calcula con **tus** precios: la IA nunca inventa un número. Además, tus **códigos de partida** (`OE.2.3.7.1`…) son la llave que une el trabajo de todos. Las listas desplegables de Erick y Gabriela leen tu columna `Código` en vivo: mientras esté vacía, ellos no tienen qué elegir.

## Qué llenar, en este orden

1. **`APUs`.** Una fila por partida. Empieza solo con las que usa el edificio de prueba (10–15) y amplía después.
   - El **precio unitario se calcula solo** (mano de obra + materiales + equipos). Llena los tres componentes, porque Gabriela necesita el desglose para sus escenarios.
   - **Merma:** escribe `5` para 5 %.
   - **Fuente obligatoria** en cada fila. Las bases evalúan "fuentes de información y supuestos explícitos".
   - **Referencia normativa:** el capítulo de la norma de metrados que respalda la partida. Aparece citado en cada alerta.
   - **Otros nombres (alias):** cómo suele aparecer la partida en presupuestos ajenos ("excav. zanjas", "c°a° columnas"), separados por punto y coma. Así la IA la reconoce aunque esté mal escrita.
2. **`Fantasmas`.** Las partidas que no se modelan en 3D pero se deducen de otra.
   - En lugar de escribir una fórmula, eliges **la medida** de una lista y escribes **un factor**. Ejemplo: acero = volumen × 120 → eliges "volumen (m3)" y escribes `120`.
   - La partida fantasma **también necesita su fila en `APUs`**, con su precio. Si no, no se puede costear.
3. **`Mapeo`.** Qué partida se cobra por cada categoría de elemento. Vale igual para Revit y para el DXF, porque la capa `MUROS` se lee como "Muros". Si una categoría tiene varias partidas (por ejemplo, muro de King Kong y muro de pandereta), usa "Si el material contiene" en **cada** fila de esa categoría.
4. **`Descripciones reales`.** Copia 40–60 líneas de presupuestos reales de Arequipa **tal como están escritas** (abreviaturas y faltas incluidas) y pon el código correcto de cada una. Con esto se mide qué tan bien acierta la IA. Sin datos reales, su "% de confianza" es solo un número inventado, y el jurado lo puede preguntar.
5. **`Presupuesto control`.** Tu presupuesto hecho a mano del edificio de prueba v1. Es la **tabla de contraste**: si KipuBIM da el mismo total, el cálculo queda verificado ante el jurado.

## Reglas que importan

- **No cambies un código que otros ya eligieron.** Si lo haces, sus celdas se marcan como "valor no válido" (triángulo rojo). Si no queda otra, avísales.
- Usa la misma unidad en `APUs` y en el presupuesto. El validador revisa que coincidan.
- Si Gabriela propone una alternativa constructiva (por ejemplo, otro tipo de ladrillo), agrega su APU.

## Cómo sabes si está bien

Avisa a Rodrigo cuando termines. Él descarga la hoja, corre el validador y te pasa tus mensajes: ❌ hay que corregir, ⚠️ revisar.
