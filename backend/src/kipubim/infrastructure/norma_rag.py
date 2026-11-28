"""RAG local offline sobre la Norma Técnica de Metrados para Obras de Edificación (R.D. 073-2010/VIVIENDA).

Extrae páginas con ``pypdf``, segmenta por encabezados ``OE.<n>...`` en fragmentos de ~400–1000
caracteres con página exacta (1-indexada), cachea en ``norma_chunks.json`` y busca con TF-IDF
sin tildes. Falla de forma segura si el PDF no existe.
"""

from __future__ import annotations

import json
import re
import unicodedata
from pathlib import Path

import numpy as np
from pydantic import BaseModel
from pypdf import PdfReader
from sklearn.feature_extraction.text import TfidfVectorizer

DEFAULT_PDF_PATH = (
    Path(__file__).resolve().parents[4]
    / "data"
    / "NORMA TÉCNICA - METRADOS PARA OBRAS DE EDIFICACION.pdf"
)

_OE_HEADING_RE = re.compile(r"^(OE\.\d+(?:\.\d+)*)\s+(.+)$")
_OE_CODE_RE = re.compile(r"\bOE\.\d+(?:\.\d+)*\b", re.IGNORECASE)
_MULTI_SPACE_RE = re.compile(r"[ \t]+")
_NON_ALNUM_RE = re.compile(r"[^a-z0-9. ]+")

MIN_CHUNK_CHARS = 380
TARGET_CHUNK_CHARS = 750
MAX_CHUNK_CHARS = 1000


def _strip_accents(text: str) -> str:
    norm = "".join(
        ch for ch in unicodedata.normalize("NFKD", text.lower()) if not unicodedata.combining(ch)
    )
    norm = norm.replace("ñ", "n")
    norm = _NON_ALNUM_RE.sub(" ", norm)
    return _MULTI_SPACE_RE.sub(" ", norm).strip()


def _clean_line(line: str) -> str:
    return _MULTI_SPACE_RE.sub(" ", line).strip()


def _split_text(text: str, max_chars: int = MAX_CHUNK_CHARS) -> list[str]:
    """Divide texto largo en bloques ~400-1000 chars respetando párrafos/oraciones."""
    text = text.strip()
    if len(text) <= max_chars:
        return [text] if text else []

    paragraphs = [p.strip() for p in re.split(r"\n{2,}", text) if p.strip()]
    chunks: list[str] = []
    current = ""

    for para in paragraphs:
        if len(para) > max_chars:
            # Dividir párrafo extenso por oraciones o corte seguro
            sentences = re.split(r"(?<=[.;:])\s+", para)
            for sent in sentences:
                sent = sent.strip()
                if not sent:
                    continue
                if len(current) + len(sent) + 1 <= max_chars:
                    current = f"{current} {sent}".strip()
                else:
                    if current:
                        chunks.append(current)
                    if len(sent) <= max_chars:
                        current = sent
                    else:
                        for i in range(0, len(sent), TARGET_CHUNK_CHARS):
                            part = sent[i : i + TARGET_CHUNK_CHARS].strip()
                            if part:
                                chunks.append(part)
                        current = ""
        elif len(current) + len(para) + 2 <= max_chars:
            current = f"{current}\n\n{para}".strip() if current else para
        else:
            if current:
                chunks.append(current)
            current = para

    if current:
        chunks.append(current)
    return chunks


class NormChunk(BaseModel):
    chunk_id: str
    section: str
    title: str
    page: int
    excerpt: str
    score: float = 0.0


def _extract_chunks_from_pdf(pdf_path: Path) -> tuple[int, list[dict]]:
    reader = PdfReader(str(pdf_path))
    total_pages = len(reader.pages)
    raw_entries: list[dict] = []

    current_section = "GENERAL"
    current_title = "Norma Técnica de Metrados para Obras de Edificación"

    for page_idx, page in enumerate(reader.pages, start=1):
        try:
            text = page.extract_text() or ""
        except Exception:
            text = ""
        lines = [_clean_line(ln) for ln in text.splitlines()]
        lines = [ln for ln in lines if ln]
        if not lines:
            continue

        # Detectar páginas de índice/TOC (muchos encabezados OE.* consecutivos con muy poco cuerpo)
        heading_indices = [i for i, ln in enumerate(lines) if _OE_HEADING_RE.match(ln)]
        if len(heading_indices) >= 10 and (len(lines) / max(len(heading_indices), 1)) < 1.8:
            continue

        page_blocks: list[tuple[str, str, list[str]]] = []
        block_lines: list[str] = []
        block_section = current_section
        block_title = current_title

        for ln in lines:
            m = _OE_HEADING_RE.match(ln)
            if m:
                if block_lines:
                    page_blocks.append((block_section, block_title, block_lines))
                    block_lines = []
                block_section = m.group(1).upper()
                block_title = m.group(2).strip(" .:-")
                current_section = block_section
                current_title = block_title
                block_lines.append(ln)
            else:
                block_lines.append(ln)

        if block_lines:
            page_blocks.append((block_section, block_title, block_lines))

        # Agrupar bloques pequeños de la misma página si quedan debajo de MIN_CHUNK_CHARS
        merged_blocks: list[tuple[str, str, str]] = []
        for sec, title, blines in page_blocks:
            body = "\n".join(blines).strip()
            if not body:
                continue
            if (
                merged_blocks
                and len(merged_blocks[-1][2]) < MIN_CHUNK_CHARS
                and len(merged_blocks[-1][2]) + len(body) + 2 <= MAX_CHUNK_CHARS
                and merged_blocks[-1][0].split(".")[:2] == sec.split(".")[:2]
            ):
                prev_sec, prev_title, prev_body = merged_blocks[-1]
                merged_blocks[-1] = (prev_sec, prev_title, f"{prev_body}\n\n{body}")
            else:
                merged_blocks.append((sec, title, body))

        for sec, title, body in merged_blocks:
            for piece in _split_text(body, max_chars=MAX_CHUNK_CHARS):
                if len(piece) < 40:
                    continue
                raw_entries.append(
                    {
                        "section": sec,
                        "title": title[:160],
                        "page": page_idx,
                        "excerpt": piece,
                    }
                )

    chunks = [
        {
            "chunk_id": f"NTM-{idx:04d}",
            **entry,
        }
        for idx, entry in enumerate(raw_entries, start=1)
    ]
    return total_pages, chunks


class NormaRag:
    """Buscador TF-IDF local sobre la Norma Técnica de Metrados (R.D. 073-2010/VIVIENDA)."""

    def __init__(
        self,
        pdf_path: Path | None = None,
        cache_dir: Path | None = None,
    ) -> None:
        self.pdf_path = Path(pdf_path) if pdf_path is not None else DEFAULT_PDF_PATH
        self.cache_dir = Path(cache_dir) if cache_dir is not None else None
        self.available: bool = False
        self.total_pages: int = 0
        self._chunks: list[dict] = []
        self._vectorizer: TfidfVectorizer | None = None
        self._matrix = None

        self._load()

    @property
    def total_chunks(self) -> int:
        return len(self._chunks)

    def _cache_file(self) -> Path | None:
        if self.cache_dir is None:
            return None
        return self.cache_dir / "norma_chunks.json"

    def _load(self) -> None:
        cache_file = self._cache_file()
        pdf_exists = self.pdf_path.is_file()
        pdf_mtime = self.pdf_path.stat().st_mtime if pdf_exists else None

        loaded_from_cache = False
        if cache_file and cache_file.is_file():
            try:
                cached = json.loads(cache_file.read_text("utf-8"))
                cached_chunks = cached.get("chunks", [])
                if cached_chunks and (
                    not pdf_exists or cached.get("pdf_mtime") == pdf_mtime
                ):
                    self.total_pages = int(cached.get("total_pages", 0))
                    self._chunks = cached_chunks
                    loaded_from_cache = True
            except Exception:
                loaded_from_cache = False

        if not loaded_from_cache:
            if not pdf_exists:
                self.available = False
                return
            try:
                self.total_pages, self._chunks = _extract_chunks_from_pdf(self.pdf_path)
            except Exception:
                self.available = False
                self._chunks = []
                return

            if cache_file and self._chunks:
                try:
                    cache_file.parent.mkdir(parents=True, exist_ok=True)
                    payload = {
                        "pdf_name": self.pdf_path.name,
                        "pdf_mtime": pdf_mtime,
                        "total_pages": self.total_pages,
                        "chunks": self._chunks,
                    }
                    cache_file.write_text(
                        json.dumps(payload, ensure_ascii=False, indent=2),
                        encoding="utf-8",
                    )
                except Exception:
                    pass

        if not self._chunks:
            self.available = False
            return

        corpus = [
            _strip_accents(f"{c['section']} {c['title']} {c['excerpt']}")
            for c in self._chunks
        ]
        self._vectorizer = TfidfVectorizer(
            analyzer="word",
            ngram_range=(1, 2),
            sublinear_tf=True,
            token_pattern=r"(?u)\b[a-z0-9][a-z0-9.]*\b",
        )
        self._matrix = self._vectorizer.fit_transform(corpus)
        self.available = True

    def search(self, query: str, top_k: int = 4) -> list[NormChunk]:
        """Devuelve los ``top_k`` fragmentos normativos más relevantes para la consulta."""
        if not self.available or not query or not query.strip() or self._vectorizer is None:
            return []

        norm_q = _strip_accents(query)
        if not norm_q:
            return []

        q_vec = self._vectorizer.transform([norm_q])
        scores = np.asarray((self._matrix @ q_vec.T).toarray()).ravel().astype(np.float64)

        # Impulso explícito si la consulta incluye un código OE.* exacto o prefijo
        q_codes = [m.group(0).upper() for m in _OE_CODE_RE.finditer(query)]
        if q_codes:
            for idx, chunk in enumerate(self._chunks):
                sec = chunk["section"].upper()
                if any(sec == qc for qc in q_codes):
                    scores[idx] += 0.65
                elif any(sec.startswith(qc + ".") or qc.startswith(sec + ".") for qc in q_codes):
                    scores[idx] += 0.30

        k = max(1, min(int(top_k), len(self._chunks)))
        order = np.argsort(-scores, kind="stable")[:k]

        results: list[NormChunk] = []
        for idx in order:
            sc = float(scores[idx])
            if sc <= 0.0:
                continue
            c = self._chunks[int(idx)]
            results.append(
                NormChunk(
                    chunk_id=c["chunk_id"],
                    section=c["section"],
                    title=c["title"],
                    page=int(c["page"]),
                    excerpt=c["excerpt"],
                    score=round(min(sc, 1.0), 4),
                )
            )
        return results
