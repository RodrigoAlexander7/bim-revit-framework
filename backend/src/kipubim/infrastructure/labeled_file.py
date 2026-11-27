"""Adaptador: set etiquetado de descripciones (CSV ``description,unit,code``)."""

from __future__ import annotations

import csv
from pathlib import Path

from ..domain.evaluation import LabeledExample
from .catalog_file import BACKEND

DEFAULT_LABELED = BACKEND / "data" / "labeled_descriptions.sample.csv"


def load_labeled(path: str | Path = DEFAULT_LABELED) -> list[LabeledExample]:
    with Path(path).open(encoding="utf-8", newline="") as fh:
        return [
            LabeledExample(row["description"], row.get("unit") or None, row["code"].strip())
            for row in csv.DictReader(fh)
        ]
