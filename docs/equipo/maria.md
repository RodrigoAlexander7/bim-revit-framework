# Guía de entrega — María (Arquitectura, modelo Revit)

**Tu entrega:** el modelo Revit en dos versiones (`edificio_v1.rvt` y `edificio_v2.rvt`). El respaldo es el JSON de cada versión, que se descarga del servidor después de sincronizar.
**No llenas ningún Excel de datos:** el plugin lee el modelo directamente. Por eso **la forma de modelar es tu formato**: si algo se modela distinto, el sistema lo mide distinto.

## Reglas de modelado (y por qué)

| Regla | Por qué |
| :--- | :--- |
| **Modelo pequeño:** 1–2 niveles, 20–40 elementos. | La demo dura 4 minutos, y cada elemento de más es algo más que verificar a mano. |
| **Cada cosa con su herramienta real:** Muro, Pilar estructural, Suelo/Losa, Viga, Puerta, Ventana. **Nunca** "Modelo genérico" ni masas. | El sistema decide qué partida cobrar según la categoría. Un modelo genérico no se sabe qué es. |
| **Niveles con nombre exacto:** `Nivel 1`, `Nivel 2`. | Así el Budget Diff dice "muro del Nivel 2" y cruza bien con el plano. |
| **Muros con una sola capa (el ladrillo), sin tarrajeo como capa.** | El tarrajeo es una partida fantasma: lo calcula el sistema. Si además viene modelado, se cobra dos veces. |
| **No modelar el acero de refuerzo.** | Se estima por cuantía (regla de Christian). |
| **Material asignado en cada tipo** (ladrillo, concreto f'c=210…). | El mapeo de Christian usa el material para elegir la partida. |
| **Nombres de tipos con un patrón fijo:** `Muro_KK18_15cm`, `Col_C210_30x50`, `Losa_Alig_20cm`. | Un nombre ordenado se clasifica solo. El único mal nombrado debe ser el error sembrado a propósito. |
| **Puertas y ventanas alojadas en su muro**, no sueltas. | El sistema descuenta los vanos del muro que las aloja. |
| **Unir geometría entre muros y columnas.** | Si no, el volumen del muro incluye la columna y se cobra el concreto dos veces. |
| **Unidades del proyecto en metros.** | Así tus tablas de planificación se comparan directo con el Excel de Christian. |
| **El punto (0,0) en la intersección de los ejes A y 1, sin rotación.** Acuérdalo con Erick. | El plano 2D y el modelo 3D se superponen por coordenadas. Si no comparten el origen, todo sale como "desfase". |

## v1 y v2: lo más delicado

- Haz `v2` con **"Guardar como" a partir de `v1`** y aplica solo los cambios ensayados (extender un muro, modificar un vano).
- **No vuelvas a modelar desde cero.** Cada elemento de Revit tiene un número (`ElementId`) y el Budget Diff compara elemento por elemento usando ese número. Si rehaces un muro, recibe otro número y el sistema lo ve como "uno borrado y uno nuevo".

## Errores sembrados (junto con Erick)

- Siembra en el modelo **un elemento duplicado** y **un tipo mal nombrado**.
- Anota el ID de cada uno: selecciona el elemento → **Gestionar → Consultar → ID de la selección**. Pásale los números a Erick para la pestaña `Errores sembrados` del Google Sheets.

## Para verificar tus números sin programar

Crea una **tabla de planificación** por categoría con: Familia y tipo, Nivel, Material, Longitud, Área y Volumen. Expórtala desde **Archivo → Exportar → Informes → Tabla de planificación**. Con ella Christian revisa los metrados, y sirve de respaldo si el plugin falla.

## Cómo entregar

Envía a Rodrigo los `.rvt` de v1 y v2 y las tablas exportadas. Después de sincronizar cada versión con el plugin, Rodrigo guarda su respaldo para el plan B con `GET /api/v1/projects/<id>/model?version=v1` (y `v2`).
