"""Puertos (interfaces) que la aplicación necesita y la infraestructura implementa.

Patrón Ports & Adapters: el servicio depende de estas abstracciones, no de archivos,
openpyxl ni HTTP. En los tests se reemplazan por dobles en memoria.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Protocol

from ..domain.models import SyncPayload
from ..domain.preliminary import BudgetRow


@dataclass
class StoredProject:
    """Entradas persistidas de un proyecto (los resultados siempre se recalculan)."""

    project_id: str
    meta: dict
    versions: dict[str, SyncPayload] = field(default_factory=dict)
    cad: SyncPayload | None = None
    preliminary_xlsx: bytes | None = None
    control_xlsx: bytes | None = None


class ProjectRepository(Protocol):
    def list_ids(self) -> list[str]: ...
    def load(self, project_id: str) -> StoredProject: ...
    def save_meta(self, project_id: str, meta: dict) -> None: ...
    def save_version(self, payload: SyncPayload) -> None: ...
    def save_cad(self, payload: SyncPayload) -> None: ...
    def save_excel(self, project_id: str, kind: str, data: bytes) -> None: ...
    def delete(self, project_id: str) -> None: ...


class BudgetReader(Protocol):
    """Lee las filas con metrado de un presupuesto (Excel, export de S10…)."""

    def read(self, data: bytes, sheet: str | None = None) -> list[BudgetRow]: ...


class AIError(RuntimeError):
    """La IA no respondió o respondió algo inutilizable."""


class TextGenerator(Protocol):
    """Modelo de lenguaje: texto (o JSON si se da ``schema``) a partir de instrucciones."""

    model: str

    def generate(self, system: str, prompt: str, schema: dict | None = None) -> str: ...
