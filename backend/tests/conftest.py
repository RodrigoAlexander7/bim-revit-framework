import os
import tempfile
from pathlib import Path

# Antes de importar la API: estado en una carpeta temporal y sin IA real.
os.environ["KIPUBIM_DATA_DIR"] = tempfile.mkdtemp(prefix="kipubim-test-")
os.environ["GEMINI_API_KEY"] = ""
os.environ["KIPUBIM_WEB_DIST"] = tempfile.mkdtemp(prefix="kipubim-web-")

import pytest  # noqa: E402

from kipubim.domain.classifier import PartidaClassifier  # noqa: E402
from kipubim.domain.models import SyncPayload  # noqa: E402
from kipubim.infrastructure.catalog_file import load_catalog  # noqa: E402

SAMPLES = Path(__file__).resolve().parents[1] / "samples"


@pytest.fixture(scope="session")
def catalog():
    return load_catalog()


@pytest.fixture(scope="session")
def classifier(catalog):
    return PartidaClassifier(catalog)


def load_sample(name: str) -> SyncPayload:
    return SyncPayload.model_validate_json((SAMPLES / name).read_text(encoding="utf-8"))
