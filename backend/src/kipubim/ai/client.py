"""Cliente mínimo de la API de Gemini (REST ``generateContent``) con caché en disco.

La caché hace la demo reproducible (misma pregunta → misma respuesta, sin red) y evita
gastar cuota al recargar la página.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Protocol

import httpx


class AIError(RuntimeError):
    """La IA no respondió o respondió algo inutilizable."""


class TextGenerator(Protocol):
    model: str

    def generate(self, system: str, prompt: str, schema: dict | None = None) -> str: ...


class GeminiClient:
    def __init__(self, api_key: str, model: str, *, base_url: str, timeout_s: float = 20.0,
                 cache_dir: Path | None = None, transport: httpx.BaseTransport | None = None):
        if not api_key:
            raise AIError("falta GEMINI_API_KEY")
        self.model = model
        self._key = api_key
        self._url = f"{base_url.rstrip('/')}/models/{model}:generateContent"
        self._cache = cache_dir
        self._http = httpx.Client(timeout=timeout_s, transport=transport)

    def _cache_path(self, body: dict) -> Path | None:
        if self._cache is None:
            return None
        digest = hashlib.sha256(
            json.dumps([self.model, body], sort_keys=True, ensure_ascii=False).encode()
        ).hexdigest()
        return self._cache / f"{digest}.json"

    def generate(self, system: str, prompt: str, schema: dict | None = None) -> str:
        config: dict = {"temperature": 0.2}
        if schema is not None:
            config |= {"responseMimeType": "application/json", "responseSchema": schema}
        body = {
            "systemInstruction": {"parts": [{"text": system}]},
            "contents": [{"role": "user", "parts": [{"text": prompt}]}],
            "generationConfig": config,
        }
        cached = self._cache_path(body)
        if cached and cached.exists():
            return json.loads(cached.read_text("utf-8"))["text"]
        try:
            r = self._http.post(self._url, json=body, headers={"x-goog-api-key": self._key})
        except httpx.HTTPError as exc:
            raise AIError(f"sin conexión con Gemini ({exc.__class__.__name__})") from exc
        if r.status_code != 200:
            detail = r.text[:200].replace(self._key, "***")
            raise AIError(f"Gemini respondió {r.status_code}: {detail}")
        try:
            parts = r.json()["candidates"][0]["content"]["parts"]
            text = "".join(p.get("text", "") for p in parts).strip()
        except (KeyError, IndexError, ValueError) as exc:
            raise AIError("respuesta de Gemini sin texto") from exc
        if not text:
            raise AIError("respuesta de Gemini vacía")
        if cached:
            cached.parent.mkdir(parents=True, exist_ok=True)
            cached.write_text(json.dumps({"text": text}, ensure_ascii=False), "utf-8")
        return text
