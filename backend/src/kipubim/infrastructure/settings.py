"""Configuración del backend (variables de entorno o ``backend/.env``).

Ver ``backend/.env.example``. Ningún secreto vive en el código ni en git.
"""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND = Path(__file__).resolve().parents[3]
REPO = BACKEND.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=BACKEND / ".env", env_file_encoding="utf-8", extra="ignore"
    )

    # Catálogo inicial. Si el equipo sube su libro, se usa el catálogo convertido.
    catalog_path: Path = Field(
        default=BACKEND / "data" / "apus_catalogo.sample.json", alias="KIPUBIM_CATALOG"
    )
    # Proyectos, versiones, datos del equipo y caché de la IA.
    data_dir: Path = Field(default=BACKEND / "var", alias="KIPUBIM_DATA_DIR")
    # Build estático de la Web App (se sirve desde el mismo proceso en la demo).
    web_dist: Path = Field(default=REPO / "web" / "build", alias="KIPUBIM_WEB_DIST")

    # IA generativa (opcional): sin clave el sistema funciona igual, sin redacción por IA.
    gemini_api_key: str = Field(default="", alias="GEMINI_API_KEY")
    gemini_model: str = Field(default="gemini-4-hydrogen", alias="GEMINI_MODEL")
    gemini_timeout_s: float = Field(default=20.0, alias="GEMINI_TIMEOUT_S")
    gemini_base_url: str = Field(
        default="https://generativelanguage.googleapis.com/v1beta", alias="GEMINI_BASE_URL"
    )

    @property
    def ai_enabled(self) -> bool:
        return bool(self.gemini_api_key.strip())


@lru_cache
def get_settings() -> Settings:
    return Settings()
