"""Persistencia en disco: un directorio por proyecto, archivos legibles.

    var/
      team/                      datos del equipo (catálogo convertido, escenarios…)
        libro.xlsx  catalog.json  team_data.json
      projects/<project_id>/
        project.json             nombre, fechas, orden de versiones, confirmaciones
        versions/<version>.json  payload tal como llegó (plugin, parser o carga web)
        cad.json                 plano 2D acumulado por nivel
        preliminary.xlsx         Excel preliminar original
        control.xlsx             presupuesto de control original

Se guardan las **entradas**, nunca los resultados: al arrancar se recalcula todo con el
motor determinista. Así un cambio de catálogo no deja presupuestos desactualizados y
cualquier número se puede reproducir desde sus fuentes.
"""

from __future__ import annotations

import json
import os
import re
import shutil
import tempfile
from pathlib import Path

from ..application.ports import StoredProject
from ..domain.models import APU, PROJECT_ID_PATTERN, SyncPayload, TeamData

_SAFE = re.compile(PROJECT_ID_PATTERN)
_SAFE_VERSION = re.compile(r"^[A-Za-z0-9._-]{1,40}$")


class StoreError(ValueError):
    pass


def _atomic_write(path: Path, data: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=f".{path.name}.")
    try:
        with os.fdopen(fd, "wb") as fh:
            fh.write(data)
        os.replace(tmp, path)
    except BaseException:
        Path(tmp).unlink(missing_ok=True)
        raise


class FileProjectRepository:
    """Implementa ``application.ports.ProjectRepository`` sobre archivos JSON/xlsx."""

    def __init__(self, root: Path):
        self.projects_dir = Path(root) / "projects"

    # -- rutas -------------------------------------------------------------- #

    def _dir(self, project_id: str) -> Path:
        if not _SAFE.match(project_id):
            raise StoreError(f"id de proyecto no válido: {project_id!r}")
        return self.projects_dir / project_id

    # -- proyectos ---------------------------------------------------------- #

    def list_ids(self) -> list[str]:
        if not self.projects_dir.exists():
            return []
        return sorted(p.name for p in self.projects_dir.iterdir()
                      if (p / "project.json").exists() and _SAFE.match(p.name))

    def save_meta(self, project_id: str, meta: dict) -> None:
        _atomic_write(self._dir(project_id) / "project.json",
                      json.dumps(meta, ensure_ascii=False, indent=2).encode("utf-8"))

    def save_version(self, payload: SyncPayload) -> None:
        if not _SAFE_VERSION.match(payload.version):
            raise StoreError(f"nombre de versión no válido: {payload.version!r}")
        path = self._dir(payload.project_id) / "versions" / f"{payload.version}.json"
        _atomic_write(path, payload.model_dump_json(indent=2).encode("utf-8"))

    def save_cad(self, payload: SyncPayload) -> None:
        _atomic_write(self._dir(payload.project_id) / "cad.json",
                      payload.model_dump_json(indent=2).encode("utf-8"))

    def save_excel(self, project_id: str, kind: str, data: bytes) -> None:
        if kind not in ("preliminary", "control"):
            raise StoreError(kind)
        _atomic_write(self._dir(project_id) / f"{kind}.xlsx", data)

    def delete(self, project_id: str) -> None:
        shutil.rmtree(self._dir(project_id), ignore_errors=True)

    def load(self, project_id: str) -> StoredProject:
        d = self._dir(project_id)
        meta = json.loads((d / "project.json").read_text(encoding="utf-8"))
        sp = StoredProject(project_id, meta)
        for version in meta.get("order", []):
            path = d / "versions" / f"{version}.json"
            if path.exists():
                sp.versions[version] = SyncPayload.model_validate_json(path.read_text("utf-8"))
        if (d / "cad.json").exists():
            sp.cad = SyncPayload.model_validate_json((d / "cad.json").read_text("utf-8"))
        for kind in ("preliminary", "control"):
            path = d / f"{kind}.xlsx"
            if path.exists():
                setattr(sp, f"{kind}_xlsx", path.read_bytes())
        return sp

class FileTeamRepository:
    """Último libro del equipo cargado y lo que se obtuvo de él (catálogo, escenarios…)."""

    def __init__(self, root: Path):
        self.dir = Path(root) / "team"

    def save(self, workbook: bytes, catalog: list[APU], team: TeamData) -> Path:
        catalog_json = json.dumps(
            {"_origen": f"Convertido desde {team.source_file} (libro del equipo).",
             "apus": [a.model_dump(mode="json", exclude_none=True) for a in catalog]},
            ensure_ascii=False, indent=2)
        _atomic_write(self.dir / "libro.xlsx", workbook)
        _atomic_write(self.dir / "catalog.json", catalog_json.encode("utf-8"))
        _atomic_write(self.dir / "team_data.json",
                      team.model_dump_json(indent=2, exclude={"catalog"}).encode("utf-8"))
        return self.dir / "catalog.json"

    def catalog_path(self) -> Path | None:
        p = self.dir / "catalog.json"
        return p if p.exists() else None

    def workbook_path(self) -> Path | None:
        p = self.dir / "libro.xlsx"
        return p if p.exists() else None

    def team(self) -> TeamData | None:
        p = self.dir / "team_data.json"
        return TeamData.model_validate_json(p.read_text("utf-8")) if p.exists() else None
