"""Libro de datos del equipo (Google Sheets → .xlsx): formato, plantilla, validador y conversor.

Las personas no técnicas llenan un Excel/Google Sheets; este paquete lo valida y lo
convierte al contrato interno (catálogo de APUs, descripciones etiquetadas, escenarios,
errores sembrados). Ver docs/equipo/README.md.
"""

from pathlib import Path

# backend/src/kipubim/infrastructure/datos/__init__.py → raíz del repositorio
REPO = Path(__file__).resolve().parents[5]
PLANTILLAS = REPO / "datos" / "plantillas"
ENTREGAS = REPO / "datos" / "entregas"
