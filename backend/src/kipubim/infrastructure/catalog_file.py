"""Adaptador: catálogo de APUs desde un archivo JSON (``{"apus": [...]}`` o lista)."""

from __future__ import annotations

import json
from pathlib import Path

from ..domain.catalog import Catalog, build_catalog

BACKEND = Path(__file__).resolve().parents[3]
DEFAULT_CATALOG = BACKEND / "data" / "apus_catalogo.sample.json"


def load_catalog(path: str | Path = DEFAULT_CATALOG) -> Catalog:
    path = Path(path)
    raw = json.loads(path.read_text(encoding="utf-8"))
    items = raw["apus"] if isinstance(raw, dict) else raw
    return build_catalog(items, str(path))
