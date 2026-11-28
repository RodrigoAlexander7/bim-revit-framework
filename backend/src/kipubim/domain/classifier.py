"""Clasificador de texto libre → código del Reglamento Nacional de Metrados.

La confianza NO es autodeclarada por un LLM: sale de dos señales medibles y reproducibles
(ver docs/arq/arquitectura-modulos.md, sección "Confianza medible"):

* ``s1``: similitud coseno entre la descripción normalizada y la partida más cercana
  del catálogo (nombre oficial + sinónimos/abreviaturas cargados por Civil).
* ``margen = s1 - s2``: diferencia frente a la segunda mejor candidata (ambigüedad).

Regla de decisión con umbrales explícitos (calibrados con ``kipubim.evaluation``):

* ``s1 < tau_min``                          → ``no_match``
* ``s1 >= tau_sim`` y ``margen >= tau_margin`` → ``accepted``
* en cualquier otro caso                    → ``review`` (revisión del ingeniero)

Puntaje mostrado: ``confidence = s1 * min(1, margen / tau_margin)``; es la similitud,
penalizada cuando hay ambigüedad.
"""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from typing import Protocol

import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer

from .catalog import Catalog
from .models import Candidate, Classification, ClassificationEvidence, Thresholds

DEFAULT_THRESHOLDS = Thresholds(tau_sim=0.55, tau_margin=0.10, tau_min=0.30)

# --------------------------------------------------------------------------- #
# Normalización de texto de presupuestos peruanos
# --------------------------------------------------------------------------- #

ABBREVIATIONS: dict[str, str] = {
    "conc": "concreto", "concr": "concreto", "cto": "concreto",
    "cs": "concreto simple", "ca": "concreto armado",
    "col": "columna", "cols": "columna", "colum": "columna",
    "vig": "viga", "vgas": "viga",
    "enc": "encofrado", "encof": "encofrado", "encofr": "encofrado",
    "desenc": "desencofrado", "desencof": "desencofrado",
    "tarr": "tarrajeo", "tarraj": "tarrajeo", "tarrajeado": "tarrajeo",
    "alb": "albanileria", "albanil": "albanileria",
    "mur": "muro", "lad": "ladrillo", "kk": "king kong",
    "zap": "zapata", "cim": "cimiento", "cimient": "cimiento",
    "sobrecim": "sobrecimiento", "scim": "sobrecimiento",
    "ac": "acero", "fierro": "acero", "fe": "acero",
    "contrap": "contrapiso", "cpiso": "contrapiso",
    "craso": "cielorraso", "cielo": "cielorraso",
    "exc": "excavacion", "excav": "excavacion",
    "elim": "eliminacion", "mat": "material", "exced": "excedente",
    "rell": "relleno", "comp": "compactado",
    "imperm": "impermeabilizacion", "pint": "pintura",
    "int": "interior", "ext": "exterior",
    "alig": "aligerada", "aligerado": "aligerada", "mac": "maciza",
    "niv": "nivelacion", "repl": "replanteo",
    "corrug": "corrugado", "grado60": "grado 60",
}

STOPWORDS = frozenset(
    "de del en y la el los las para con a al por un una e o segun incluye inc".split()
)

_NON_ALNUM = re.compile(r"[^a-z0-9 ]+")
_C_DEGREE = re.compile(r"\bc\s*[°º]")
_KK = re.compile(r"\bk\.\s*k\.?")
_FC = re.compile(r"f\s*'\s*c")
_FY = re.compile(r"f\s*'?\s*y")


def _strip_accents(text: str) -> str:
    return "".join(
        ch for ch in unicodedata.normalize("NFKD", text) if not unicodedata.combining(ch)
    )


def _singular(token: str) -> str:
    # "interiores" → "interior", "paredes" → "pared", "provisionales" → "provisional"
    if len(token) > 5 and token.endswith("es") and token[-3] in "rlndz":
        return token[:-2]
    if len(token) > 4 and token.endswith("s") and not token.endswith("ss"):
        return token[:-1]
    return token


def normalize(text: str) -> str:
    """Texto canónico: minúsculas, sin tildes, abreviaturas expandidas, sin stopwords."""
    text = text.lower()
    text = _KK.sub(" kk ", text)  # "K.K." → kk → king kong
    text = _C_DEGREE.sub(" concreto ", text)  # "C°A°" → concreto
    text = text.replace("°", " ").replace("º", " ")
    text = _FC.sub(" fc ", text)
    text = _FY.sub(" fy ", text)
    text = _strip_accents(text)
    text = text.replace("ñ", "n")
    text = _NON_ALNUM.sub(" ", text)
    out: list[str] = []
    for token in text.split():
        expanded = ABBREVIATIONS.get(token, token)
        for sub in expanded.split():
            if sub in STOPWORDS:
                continue
            out.append(_singular(sub))
    return " ".join(out)


UNIT_ALIASES: dict[str, str] = {
    "m3": "m3", "m³": "m3", "mt3": "m3",
    "m2": "m2", "m²": "m2", "mt2": "m2",
    "m": "m", "ml": "m", "mt": "m", "mts": "m",
    "kg": "kg", "kgs": "kg", "kilo": "kg",
    "und": "und", "u": "und", "unid": "und", "un": "und", "pza": "und",
    "pto": "pto", "ptos": "pto", "punto": "pto", "puntos": "pto",
    "glb": "glb", "gb": "glb", "global": "glb",
}


def normalize_unit(unit: str | None) -> str | None:
    if unit is None:
        return None
    key = unit.strip().lower().replace(".", "")
    return UNIT_ALIASES.get(key, key or None)


# --------------------------------------------------------------------------- #
# Vectorización (intercambiable por embeddings semánticos)
# --------------------------------------------------------------------------- #


class Embedder(Protocol):
    method: str

    def fit(self, documents: Sequence[str]) -> None: ...

    def transform(self, texts: Sequence[str]) -> np.ndarray:
        """Matriz (n_textos × dim) con filas de norma L2 = 1."""
        ...


class TfidfCharEmbedder:
    """Vectores TF-IDF de n-gramas de caracteres: robustos a abreviaturas y errores de tipeo.

    Totalmente offline y determinista (mismo catálogo → mismos vectores).
    """

    method = "tfidf_char_ngram_cosine"

    def __init__(self, ngram_range: tuple[int, int] = (2, 5)):
        self._vectorizer = TfidfVectorizer(
            analyzer="char_wb", ngram_range=ngram_range, sublinear_tf=True
        )

    def fit(self, documents: Sequence[str]) -> None:
        self._vectorizer.fit(documents)

    def transform(self, texts: Sequence[str]) -> np.ndarray:
        # TfidfVectorizer ya normaliza cada fila a norma L2 = 1.
        return self._vectorizer.transform(texts).toarray()


class HybridTfidfEmbedder:
    """Combina n-gramas de caracteres (abreviaturas, tipeo) con palabras (términos decisivos
    como "placa", "viga", "columna").

    Se concatenan ambos vectores escalados por ``sqrt(w)`` y ``sqrt(1-w)``, así el producto
    punto es exactamente ``w·cos_caracteres + (1-w)·cos_palabras`` y la norma sigue siendo 1.
    """

    method = "tfidf_char+word_cosine"

    def __init__(self, char_weight: float = 0.5):
        self.char_weight = char_weight
        self._char = TfidfVectorizer(analyzer="char_wb", ngram_range=(2, 5), sublinear_tf=True)
        self._word = TfidfVectorizer(analyzer="word", ngram_range=(1, 2), sublinear_tf=True,
                                     token_pattern=r"(?u)\b\w+\b")

    def fit(self, documents: Sequence[str]) -> None:
        self._char.fit(documents)
        self._word.fit(documents)

    def transform(self, texts: Sequence[str]) -> np.ndarray:
        c = self._char.transform(texts).toarray() * np.sqrt(self.char_weight)
        w = self._word.transform(texts).toarray() * np.sqrt(1.0 - self.char_weight)
        out = np.hstack([c, w])
        # Si un texto no comparte ninguna palabra con el catálogo, su parte de palabras es 0;
        # se renormaliza para que la similitud siga en [0, 1] y sea comparable.
        norms = np.linalg.norm(out, axis=1, keepdims=True)
        norms[norms == 0] = 1.0
        return out / norms


# --------------------------------------------------------------------------- #
# Clasificador
# --------------------------------------------------------------------------- #


@dataclass(frozen=True)
class _Doc:
    code: str
    text: str


class PartidaClassifier:
    def __init__(
        self,
        catalog: Catalog,
        thresholds: Thresholds = DEFAULT_THRESHOLDS,
        embedder: Embedder | None = None,
        top_k: int = 3,
    ):
        self.catalog = catalog
        self.thresholds = thresholds
        self.top_k = top_k
        self.embedder: Embedder = embedder or HybridTfidfEmbedder()
        self._codes: list[str] = list(catalog.apus)
        self._code_index = {code: i for i, code in enumerate(self._codes)}
        docs: list[_Doc] = []
        for apu in catalog.apus.values():
            for text in [apu.name, *apu.aliases]:
                docs.append(_Doc(apu.code, normalize(text)))
        self._docs = docs
        self.embedder.fit([d.text for d in docs])
        self._doc_vectors = self.embedder.transform([d.text for d in docs])
        # Matriz doc → código para quedarnos con la mejor similitud por partida.
        self._doc_code_idx = np.array([self._code_index[d.code] for d in docs])

    @property
    def codes(self) -> list[str]:
        """Códigos en el orden de las columnas de ``similarity_matrix``."""
        return list(self._codes)

    # -- similitudes --------------------------------------------------------- #

    def similarity_matrix(self, texts: Sequence[str]) -> np.ndarray:
        """(n_textos × n_partidas): similitud máxima de cada texto con cada partida."""
        if not texts:
            return np.zeros((0, len(self._codes)))
        vectors = self.embedder.transform([normalize(t) for t in texts])
        doc_sims = vectors @ self._doc_vectors.T
        out = np.full((len(texts), len(self._codes)), -1.0)
        for j, code_idx in enumerate(self._doc_code_idx):
            np.maximum(out[:, code_idx], doc_sims[:, j], out=out[:, code_idx])
        return np.clip(out, 0.0, 1.0)

    def code_column(self, code: str) -> int:
        return self._code_index[code]

    # -- clasificación ------------------------------------------------------- #

    def classify(
        self,
        text: str,
        unit: str | None = None,
        restrict_codes: Iterable[str] | None = None,
    ) -> Classification:
        return self.classify_many([text], [unit], restrict_codes)[0]

    def classify_many(
        self,
        texts: Sequence[str],
        units: Sequence[str | None] | None = None,
        restrict_codes: Iterable[str] | None = None,
    ) -> list[Classification]:
        sims = self.similarity_matrix(texts)
        allowed = None
        if restrict_codes is not None:
            allowed = np.array([self._code_index[c] for c in restrict_codes])
        units = units or [None] * len(texts)
        return [
            self._decide(text, sims[i], units[i], allowed) for i, text in enumerate(texts)
        ]

    def _decide(
        self,
        text: str,
        row: np.ndarray,
        unit: str | None,
        allowed: np.ndarray | None,
    ) -> Classification:
        th = self.thresholds
        if allowed is not None:
            masked = np.full_like(row, -1.0)
            masked[allowed] = row[allowed]
            row = masked
        order = np.argsort(-row, kind="stable")[: max(self.top_k, 2)]
        candidates = [
            Candidate(
                code=self._codes[i],
                name=self.catalog.apus[self._codes[i]].name,
                similarity=round(float(row[i]), 4),
            )
            for i in order
            if row[i] >= 0
        ]
        s1 = candidates[0].similarity if candidates else 0.0
        s2 = candidates[1].similarity if len(candidates) > 1 else 0.0
        margin = round(s1 - s2, 4)
        confidence = round(s1 * min(1.0, margin / th.tau_margin), 4) if th.tau_margin else s1

        flags: list[str] = []
        top = candidates[0] if candidates else None
        norm_unit = normalize_unit(unit)
        if top and norm_unit and norm_unit != normalize_unit(self.catalog.apus[top.code].unit):
            flags.append("unit_mismatch")

        if top is None or s1 < th.tau_min:
            status, code, name = "no_match", None, None
        elif s1 >= th.tau_sim and margin >= th.tau_margin and not flags:
            status, code, name = "accepted", top.code, top.name
        else:
            status, code, name = "review", top.code, top.name

        evidence = ClassificationEvidence(
            method=self.embedder.method,
            normalized_text=normalize(text),
            similarity_top1=s1,
            similarity_top2=s2,
            margin=margin,
            thresholds=th,
            candidates=candidates[: self.top_k],
            flags=flags,
        )
        return Classification(
            code=code,
            name=name,
            confidence=confidence,
            requires_engineer_review=status != "accepted",
            status=status,
            evidence=evidence,
        )
