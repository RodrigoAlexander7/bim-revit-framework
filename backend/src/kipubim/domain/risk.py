"""Motor determinista de análisis de riesgo de costos mediante simulación Monte Carlo.

Usa ``numpy.random.default_rng(seed)`` para garantizar reproducibilidad total (misma semilla
→ idénticos percentiles P50/P80/P95, histograma y drivers de sensibilidad).
"""

from __future__ import annotations

import unicodedata
from collections import defaultdict
from decimal import ROUND_HALF_UP, Decimal

import numpy as np
from pydantic import BaseModel

from .models import BudgetLine, ModelBudget
from .phases import compute_totals

PEN_STEP = Decimal("0.01")
REF_USD_PEN = 3.75

REGIONAL_INDICES: dict[str, dict[str, str | float]] = {
    "arequipa": {"label": "Arequipa (Área INEI 6)", "factor": 1.00},
    "lima": {"label": "Lima (Área INEI 2)", "factor": 0.98},
    "cusco": {"label": "Cusco (Área INEI 4)", "factor": 1.04},
    "trujillo": {"label": "Trujillo (Área INEI 1)", "factor": 0.99},
}

# (driver_name, volatility_pct, usd_sensitive, usd_pass_through_weight)
_DRIVER_SPECS: dict[str, tuple[float, bool, float]] = {
    "Acero de refuerzo": (14.0, True, 0.70),
    "Concreto y Cemento": (9.0, False, 0.15),
    "Encofrado y Madera": (10.0, False, 0.20),
    "Albañilería y Muros": (8.0, False, 0.10),
    "Instalaciones (SAN / ELE)": (12.0, True, 0.55),
    "Acabados y Pintura": (11.0, True, 0.40),
    "Movimiento de Tierras y Otros": (13.0, False, 0.15),
}


def _money(value: Decimal | float) -> Decimal:
    return Decimal(str(value)).quantize(PEN_STEP, rounding=ROUND_HALF_UP)


def _norm(text: str) -> str:
    stripped = "".join(
        ch for ch in unicodedata.normalize("NFKD", text.lower()) if not unicodedata.combining(ch)
    )
    return stripped.replace("ñ", "n")


def _classify_driver(line: BudgetLine) -> str:
    code_u = line.code.strip().upper()
    name_n = _norm(line.name)

    if any(k in name_n for k in ("acero", "fierro", "corrugado", "armadura")):
        return "Acero de refuerzo"
    if any(k in name_n for k in ("encofrado", "desencofrado", "madera")):
        return "Encofrado y Madera"
    if any(k in name_n for k in ("excavaci", "eliminaci", "relleno", "movimiento")):
        return "Movimiento de Tierras y Otros"
    if any(k in name_n for k in ("concreto", "cemento", "zapata", "columna", "viga", "losa", "placa")):
        if not any(k in name_n for k in ("tarrajeo", "pintura", "cielorraso")):
            return "Concreto y Cemento"
    if code_u.startswith(("SAN", "ELE", "OE.4", "OE.5")) or any(
        k in name_n
        for k in (
            "tuber",
            "desag",
            "inodoro",
            "lavatorio",
            "ducha",
            "alumbrado",
            "tomacorriente",
            "tablero",
            "luminaria",
            "comunicacion",
        )
    ):
        return "Instalaciones (SAN / ELE)"
    if any(k in name_n for k in ("tarrajeo", "pintura", "ceramico", "porcelanato", "piso", "contrazocalo", "cielorraso", "impermeabiliz")):
        return "Acabados y Pintura"
    if code_u.startswith(("ARQ-001", "ARQ-009", "ARQ-010", "OE.3.1", "OE.3.5", "OE.3.6")) or any(
        k in name_n for k in ("muro", "ladrillo", "albanil", "puerta", "ventana")
    ):
        return "Albañilería y Muros"
    if code_u.startswith(("EST", "OE.2")):
        return "Concreto y Cemento"
    if code_u.startswith(("ARQ", "OE.3")):
        return "Acabados y Pintura"
    return "Movimiento de Tierras y Otros"


class RiskBin(BaseModel):
    min_pen: float
    max_pen: float
    count: int


class RiskDriver(BaseModel):
    driver: str
    base_pen: Decimal
    volatility_pct: float
    usd_sensitive: bool
    low_impact_pen: Decimal
    high_impact_pen: Decimal
    variance_share_pct: float


class RiskReport(BaseModel):
    project_id: str
    version: str
    region: str
    region_label: str
    region_factor: float
    usd_pen_rate: float
    usd_source: str
    bcrp_index_factor: float = 1.0
    iterations: int
    seed: int
    base_direct_pen: Decimal
    base_total_pen: Decimal
    p50_total_pen: Decimal
    p80_total_pen: Decimal
    p95_total_pen: Decimal
    recommended_contingency_pen: Decimal
    recommended_contingency_pct: float
    histogram: list[RiskBin]
    drivers: list[RiskDriver]
    assumptions: list[str]


def run_risk_simulation(
    budget: ModelBudget,
    region: str = "arequipa",
    usd_pen_rate: float = 3.75,
    usd_source: str = "referencia_local",
    bcrp_index_factor: float = 1.0,
    iterations: int = 1000,
    seed: int = 42,
    gg_pct: float = 10.0,
    utility_pct: float = 8.0,
    igv_pct: float = 18.0,
) -> RiskReport:
    """Ejecuta simulación Monte Carlo determinista para cuantificar contingencia P80/P95."""
    region_key = (region or "arequipa").strip().lower()
    if region_key not in REGIONAL_INDICES:
        region_key = "arequipa"
    region_info = REGIONAL_INDICES[region_key]
    region_label = str(region_info["label"])
    region_factor = float(region_info["factor"])

    n_iter = max(100, min(int(iterations), 20000))
    safe_usd = float(usd_pen_rate) if usd_pen_rate and usd_pen_rate > 0 else REF_USD_PEN
    safe_bcrp = float(bcrp_index_factor) if bcrp_index_factor and bcrp_index_factor > 0 else 1.0
    usd_ratio = safe_usd / REF_USD_PEN

    # Agrupar costo directo por driver de riesgo aplicando factor regional, índice BCRP y tipo de cambio
    raw_by_driver: dict[str, Decimal] = defaultdict(lambda: Decimal("0.00"))
    for line in budget.lines:
        drv = _classify_driver(line)
        raw_by_driver[drv] += line.subtotal_pen

    adjusted_by_driver: dict[str, Decimal] = {}
    for drv, raw_amount in raw_by_driver.items():
        if raw_amount <= 0:
            continue
        _, usd_sensitive, usd_weight = _DRIVER_SPECS[drv]
        fx_mult = (1.0 + usd_weight * (usd_ratio - 1.0)) if usd_sensitive else 1.0
        adj = raw_amount * Decimal(str(region_factor * safe_bcrp * fx_mult))
        adjusted_by_driver[drv] = _money(adj)

    base_direct = _money(sum(adjusted_by_driver.values(), Decimal("0.00")))
    base_totals = compute_totals(
        base_direct, gg_pct=gg_pct, utility_pct=utility_pct, igv_pct=igv_pct
    )
    base_total = base_totals.total_pen

    assumptions = [
        f"Simulación Monte Carlo determinista ({n_iter:,} iteraciones, semilla={seed}).",
        f"Índice regional aplicado: {region_label} (factor {region_factor:.2f}) e índice macro BCRP={safe_bcrp:.3f}.",
        f"Tipo de cambio USD/PEN={safe_usd:.3f} ({usd_source}); volatilidad cambiaria modelada ±4.5 % en partidas sensibles al dólar.",
        "Distribuciones triangulares asimétricas (sesgo positivo típico de sobrecostos en edificación) por grupo de insumos.",
        "Contingencia recomendada definida como P80 menos presupuesto base total (incluye GG, utilidad e IGV).",
    ]

    if base_total <= 0 or not adjusted_by_driver:
        return RiskReport(
            project_id=budget.project_id,
            version=budget.version,
            region=region_key,
            region_label=region_label,
            region_factor=region_factor,
            usd_pen_rate=round(safe_usd, 4),
            usd_source=usd_source,
            bcrp_index_factor=safe_bcrp,
            iterations=n_iter,
            seed=seed,
            base_direct_pen=Decimal("0.00"),
            base_total_pen=Decimal("0.00"),
            p50_total_pen=Decimal("0.00"),
            p80_total_pen=Decimal("0.00"),
            p95_total_pen=Decimal("0.00"),
            recommended_contingency_pen=Decimal("0.00"),
            recommended_contingency_pct=0.0,
            histogram=[],
            drivers=[],
            assumptions=assumptions,
        )

    overhead_mult = (1.0 + (gg_pct + utility_pct) / 100.0) * (1.0 + igv_pct / 100.0)
    rng = np.random.default_rng(seed)

    # Shock cambiario compartido entre partidas sensibles al USD (correlación macro)
    fx_shock = rng.normal(loc=0.0, scale=0.045, size=n_iter)
    fx_shock = np.clip(fx_shock, -0.15, 0.25)

    sim_by_driver_total: dict[str, np.ndarray] = {}
    sim_total = np.zeros(n_iter, dtype=np.float64)

    # Orden determinista de iteración sobre drivers para reproducibilidad exacta
    for drv in _DRIVER_SPECS:
        if drv not in adjusted_by_driver:
            continue
        vol_pct, usd_sensitive, usd_weight = _DRIVER_SPECS[drv]
        vol = vol_pct / 100.0
        # Distribución triangular asimétrica: baja -0.65*vol, moda 0, alta +1.35*vol
        local_shock = rng.triangular(left=-0.65 * vol, mode=0.0, right=1.35 * vol, size=n_iter)
        combined_shock = local_shock + (fx_shock * usd_weight if usd_sensitive else 0.0)
        factor = np.clip(1.0 + combined_shock, 0.5, 2.5)
        drv_total = float(adjusted_by_driver[drv]) * overhead_mult * factor
        sim_by_driver_total[drv] = drv_total
        sim_total += drv_total

    p50, p80, p95 = np.percentile(sim_total, [50, 80, 95])
    p50_dec = _money(float(p50))
    p80_dec = _money(float(p80))
    p95_dec = _money(float(p95))

    contingency_pen = max(Decimal("0.00"), _money(p80_dec - base_total))
    contingency_pct = round(float(contingency_pen / base_total * Decimal("100")), 2)

    # Histograma de 16 intervalos
    counts, edges = np.histogram(sim_total, bins=16)
    histogram = [
        RiskBin(
            min_pen=round(float(edges[i]), 2),
            max_pen=round(float(edges[i + 1]), 2),
            count=int(counts[i]),
        )
        for i in range(len(counts))
    ]

    # Contribución de cada driver a la varianza total (Tornado)
    total_var = float(np.var(sim_total))
    raw_covs: dict[str, float] = {}
    for drv, arr in sim_by_driver_total.items():
        if total_var > 0:
            cov = float(np.cov(arr, sim_total, ddof=0)[0, 1])
            raw_covs[drv] = max(0.0, cov)
        else:
            raw_covs[drv] = 0.0
    cov_sum = sum(raw_covs.values())

    drivers: list[RiskDriver] = []
    for drv, arr in sim_by_driver_total.items():
        vol_pct, usd_sensitive, _ = _DRIVER_SPECS[drv]
        drv_base_total = float(adjusted_by_driver[drv]) * overhead_mult
        d_p10, d_p90 = np.percentile(arr, [10, 90])
        share = round(raw_covs[drv] / cov_sum * 100.0, 2) if cov_sum > 0 else 0.0
        drivers.append(
            RiskDriver(
                driver=drv,
                base_pen=adjusted_by_driver[drv],
                volatility_pct=vol_pct,
                usd_sensitive=usd_sensitive,
                low_impact_pen=_money(float(d_p10 - drv_base_total)),
                high_impact_pen=_money(float(d_p90 - drv_base_total)),
                variance_share_pct=share,
            )
        )

    drivers.sort(key=lambda d: (d.variance_share_pct, float(d.high_impact_pen - d.low_impact_pen)), reverse=True)

    return RiskReport(
        project_id=budget.project_id,
        version=budget.version,
        region=region_key,
        region_label=region_label,
        region_factor=region_factor,
        usd_pen_rate=round(safe_usd, 4),
        usd_source=usd_source,
        bcrp_index_factor=safe_bcrp,
        iterations=n_iter,
        seed=seed,
        base_direct_pen=base_direct,
        base_total_pen=base_total,
        p50_total_pen=p50_dec,
        p80_total_pen=p80_dec,
        p95_total_pen=p95_dec,
        recommended_contingency_pen=contingency_pen,
        recommended_contingency_pct=contingency_pct,
        histogram=histogram,
        drivers=drivers,
        assumptions=assumptions,
    )
