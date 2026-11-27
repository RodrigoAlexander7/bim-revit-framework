"""IA generativa (Gemini) con tres reglas: nunca calcula, nunca decide sola, siempre se verifica.

* **Redacta** informes ejecutivos a partir de hechos ya calculados por el motor. Cada cifra
  del texto se compara contra las cifras de los hechos; si aparece una sola cifra que no
  estaba, el texto se descarta y se usa la plantilla determinista.
* **Opina** sobre clasificaciones en revisión eligiendo SOLO entre las candidatas que ya
  encontró el clasificador medible; el ingeniero aprueba.
* Si no hay clave, no hay red o la respuesta no pasa la verificación, el sistema sigue
  funcionando igual (degradación explícita, nunca silenciosa).
"""
