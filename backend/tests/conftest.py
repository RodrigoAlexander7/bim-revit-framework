from pathlib import Path

import pytest

from kipubim.catalog import load_catalog
from kipubim.classifier import PartidaClassifier
from kipubim.models import SyncPayload

SAMPLES = Path(__file__).resolve().parents[1] / "samples"


@pytest.fixture(scope="session")
def catalog():
    return load_catalog()


@pytest.fixture(scope="session")
def classifier(catalog):
    return PartidaClassifier(catalog)


def load_sample(name: str) -> SyncPayload:
    return SyncPayload.model_validate_json((SAMPLES / name).read_text(encoding="utf-8"))
