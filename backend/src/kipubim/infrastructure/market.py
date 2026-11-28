"""Instantánea de mercado peruano: tipo de cambio USD/PEN (BCRPData / fallback) y benchmarks.

Intenta consultar la API oficial **BCRPData** con timeout corto; si no responde, usa
``open.er-api.com`` y, si no hay conexión, cae de forma segura a valores referenciales
offline (``usd_pen_rate=3.75``, ``live=False``). Cachea 1 hora en memoria.
"""

from __future__ import annotations

import time
from datetime import UTC, datetime

import httpx
from pydantic import BaseModel

from ..domain.risk import REGIONAL_INDICES

CACHE_TTL_SECONDS = 3600.0
DEFAULT_USD_PEN = 3.75

_BCRP_ENDPOINTS: tuple[tuple[str, str], ...] = (
    ("PD04637PD", "https://estadisticas.bcrp.gob.pe/estadisticas/series/api/PD04637PD/json"),
    ("PN01207PM", "https://estadisticas.bcrp.gob.pe/estadisticas/series/api/PN01207PM/json"),
)
_FALLBACK_FX_URL = "https://open.er-api.com/v6/latest/USD"

MATERIAL_BENCHMARKS: list[dict] = [
    {
        "material": "Cemento Portland Tipo I (Sol / Yura 42.5 kg)",
        "unit": "bolsa",
        "arequipa_pen": "29.50 – 32.00",
        "lima_pen": "28.50 – 31.00",
        "referential": True,
        "status": "Referencial (validar con cotización vigente)",
    },
    {
        "material": "Acero corrugado fy=4200 kg/cm2 (varilla 1/2\" × 9 m)",
        "unit": "varilla",
        "arequipa_pen": "37.50 – 41.50",
        "lima_pen": "36.50 – 40.00",
        "referential": True,
        "status": "Referencial (sensible a USD/PEN y precio internacional del acero)",
    },
    {
        "material": "Ladrillo King Kong 18 huecos (9×13×24 cm)",
        "unit": "millar",
        "arequipa_pen": "980.00 – 1,180.00",
        "lima_pen": "950.00 – 1,150.00",
        "referential": True,
        "status": "Referencial (puesto en obra, sujeto a flete local)",
    },
    {
        "material": "Cerámico esmaltado nacional 45×45 cm",
        "unit": "m2",
        "arequipa_pen": "26.00 – 38.00",
        "lima_pen": "25.00 – 36.00",
        "referential": True,
        "status": "Referencial (solo material, sin pegamento ni fragua)",
    },
    {
        "material": "Porcelanato esmaltado 60×60 cm",
        "unit": "m2",
        "arequipa_pen": "48.00 – 75.00",
        "lima_pen": "45.00 – 70.00",
        "referential": True,
        "status": "Referencial (sensible a tipo de cambio USD/PEN)",
    },
]

SUPPLIER_NOTE = (
    "Precios de insumos estrictamente referenciales para evaluación académica y paramétrica "
    "en Arequipa y Lima. Integración futura en hoja de ruta: cotización directa vía "
    "marketplaces B2B de construcción como Equip Construye y distribuidores ferreteros locales."
)


class MarketSnapshot(BaseModel):
    usd_pen_rate: float
    source: str
    updated_at: str
    live: bool
    bcrp_series: str | None = None
    regions: dict[str, dict]
    supplier_note: str
    material_benchmarks: list[dict]


_cache_snapshot: MarketSnapshot | None = None
_cache_timestamp: float = 0.0


def _parse_bcrp_latest(data: dict) -> float | None:
    periods = data.get("periods")
    if not isinstance(periods, list):
        return None
    for period in reversed(periods):
        values = period.get("values") if isinstance(period, dict) else None
        if not isinstance(values, list) or not values:
            continue
        raw = str(values[0]).strip().replace(",", ".")
        if not raw or raw.lower() in ("n.d.", "nd", "null", "none", "-"):
            continue
        try:
            val = float(raw)
        except ValueError:
            continue
        if 2.0 <= val <= 6.0:
            return round(val, 4)
    return None


def _fetch_bcrp() -> tuple[float, str, str] | None:
    for series_code, url in _BCRP_ENDPOINTS:
        try:
            with httpx.Client(timeout=3.0, follow_redirects=True) as client:
                resp = client.get(url, headers={"Accept": "application/json"})
                if resp.status_code != 200:
                    continue
                rate = _parse_bcrp_latest(resp.json())
                if rate is not None:
                    return (
                        rate,
                        f"BCRPData API (serie {series_code})",
                        series_code,
                    )
        except Exception:
            continue
    return None


def _fetch_open_er() -> tuple[float, str] | None:
    try:
        with httpx.Client(timeout=2.5, follow_redirects=True) as client:
            resp = client.get(_FALLBACK_FX_URL, headers={"Accept": "application/json"})
            if resp.status_code != 200:
                return None
            rates = resp.json().get("rates")
            if isinstance(rates, dict) and "PEN" in rates:
                val = float(rates["PEN"])
                if 2.0 <= val <= 6.0:
                    return (round(val, 4), "Open Exchange Rates API (USD/PEN)")
    except Exception:
        return None
    return None


def get_market_snapshot(force_refresh: bool = False) -> MarketSnapshot:
    """Obtiene el tipo de cambio USD/PEN en vivo (BCRPData → fallback → offline) con caché de 1 h."""
    global _cache_snapshot, _cache_timestamp

    now = time.monotonic()
    if (
        not force_refresh
        and _cache_snapshot is not None
        and (now - _cache_timestamp) < CACHE_TTL_SECONDS
    ):
        return _cache_snapshot

    updated_at = datetime.now(UTC).isoformat()
    usd_rate = DEFAULT_USD_PEN
    source = "referencia_local (offline)"
    live = False
    bcrp_series: str | None = None

    bcrp_result = _fetch_bcrp()
    if bcrp_result is not None:
        usd_rate, source, bcrp_series = bcrp_result
        live = True
    else:
        er_result = _fetch_open_er()
        if er_result is not None:
            usd_rate, source = er_result
            live = True

    snapshot = MarketSnapshot(
        usd_pen_rate=usd_rate,
        source=source,
        updated_at=updated_at,
        live=live,
        bcrp_series=bcrp_series,
        regions={k: dict(v) for k, v in REGIONAL_INDICES.items()},
        supplier_note=SUPPLIER_NOTE,
        material_benchmarks=[dict(item) for item in MATERIAL_BENCHMARKS],
    )
    _cache_snapshot = snapshot
    _cache_timestamp = now
    return snapshot
