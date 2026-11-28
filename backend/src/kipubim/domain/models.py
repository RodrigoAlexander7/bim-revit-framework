"""Contrato de datos único (ver docs/arq/contrato-datos.md).

Todos los conectores (plugin Revit, parser DXF/IFC, carga web) producen `SyncPayload`.
Los montos se manejan con `Decimal` para que el cálculo sea exacto y reproducible.
"""

from __future__ import annotations

from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, Field

# --------------------------------------------------------------------------- #
# 1. Extracción BIM/CAD
# --------------------------------------------------------------------------- #

Vec3 = tuple[float, float, float]


class Geometry(BaseModel):
    length_m: float | None = None
    height_m: float | None = None
    thickness_m: float | None = None
    width_m: float | None = None
    area_m2: float | None = None
    lateral_area_m2: float | None = None
    volume_m3: float | None = None
    bbox_min: Vec3 | None = None
    bbox_max: Vec3 | None = None


class Element(BaseModel):
    element_id: str
    global_id: str | None = None
    source_type: Literal["bim_3d", "cad_2d"] = "bim_3d"
    category: str
    family_name: str = ""
    type_name: str = ""
    level: str | None = None
    material: str | None = None
    geometry: Geometry = Field(default_factory=Geometry)
    hosted_elements: list[str] = Field(default_factory=list)
    # Parámetros adicionales (ej. "rebar_modeled": true, "layer": "MUROS").
    parameters: dict[str, float | int | str | bool] = Field(default_factory=dict)


class SyncPayload(BaseModel):
    project_id: str
    version: str
    source: str = "web_upload"
    timestamp: str | None = None
    elements: list[Element]


# --------------------------------------------------------------------------- #
# 2. Catálogo de APUs
# --------------------------------------------------------------------------- #


class GhostDependency(BaseModel):
    """Partida dependiente que no se modela en 3D (encofrado, acero por cuantía, tarrajeo...)."""

    code: str
    name: str
    formula: str
    unit: str
    condition: str | None = None
    assumption: str | None = None


class AppliesTo(BaseModel):
    """Regla determinista para asignar la partida base a un elemento."""

    categories: list[str] = Field(default_factory=list)
    material_keywords: list[str] = Field(default_factory=list)


class APUComponents(BaseModel):
    mano_obra_pen: Decimal = Decimal("0")
    materiales_pen: Decimal = Decimal("0")
    equipos_pen: Decimal = Decimal("0")


class APU(BaseModel):
    code: str
    name: str
    unit: str
    source: str
    unit_price_pen: Decimal
    waste_factor_pct: float = 0.0
    labor_hours_per_unit: float = 0.0
    components: APUComponents = Field(default_factory=APUComponents)
    norm_reference: str | None = None
    aliases: list[str] = Field(default_factory=list)
    # Fórmula del metrado base cuando la partida se asigna directamente al elemento.
    quantity_formula: str | None = None
    applies_to: AppliesTo | None = None
    ghost_dependencies: list[GhostDependency] = Field(default_factory=list)


# --------------------------------------------------------------------------- #
# Clasificación IA con evidencia medible
# --------------------------------------------------------------------------- #

ClassificationStatus = Literal["accepted", "review", "no_match", "confirmed"]


class Candidate(BaseModel):
    code: str
    name: str
    similarity: float


class Thresholds(BaseModel):
    tau_sim: float
    tau_margin: float
    tau_min: float


class ClassificationEvidence(BaseModel):
    method: str
    normalized_text: str
    similarity_top1: float
    similarity_top2: float
    margin: float
    thresholds: Thresholds
    candidates: list[Candidate]
    flags: list[str] = Field(default_factory=list)


class Classification(BaseModel):
    code: str | None
    name: str | None
    confidence: float
    requires_engineer_review: bool
    status: ClassificationStatus
    evidence: ClassificationEvidence


# --------------------------------------------------------------------------- #
# Presupuesto calculado por el motor determinista
# --------------------------------------------------------------------------- #


class BudgetLine(BaseModel):
    code: str
    name: str
    unit: str
    quantity: Decimal
    unit_price_pen: Decimal
    subtotal_pen: Decimal
    element_id: str
    origin: Literal["modeled", "ghost"]
    formula: str
    apu_source: str
    norm_reference: str | None = None
    assignment: Literal["rule", "ai", "ai_review"] = "rule"
    assumption: str | None = None


class UnassignedElement(BaseModel):
    element_id: str
    category: str
    family_name: str
    reason: str
    classification: Classification | None = None


class ModelBudget(BaseModel):
    project_id: str
    version: str
    lines: list[BudgetLine]
    unassigned: list[UnassignedElement]
    element_classifications: dict[str, Classification] = Field(default_factory=dict)
    total_cost_pen: Decimal

    def quantity_by_code(self) -> dict[str, Decimal]:
        out: dict[str, Decimal] = {}
        for line in self.lines:
            out[line.code] = out.get(line.code, Decimal("0")) + line.quantity
        return out

    def subtotal_by_code(self) -> dict[str, Decimal]:
        out: dict[str, Decimal] = {}
        for line in self.lines:
            out[line.code] = out.get(line.code, Decimal("0")) + line.subtotal_pen
        return out

    def subtotal_by_element(self) -> dict[str, Decimal]:
        out: dict[str, Decimal] = {}
        for line in self.lines:
            out[line.element_id] = out.get(line.element_id, Decimal("0")) + line.subtotal_pen
        return out


# --------------------------------------------------------------------------- #
# Presupuesto preliminar (Excel) clasificado
# --------------------------------------------------------------------------- #


class PreliminaryLine(BaseModel):
    row: int
    item: str | None = None
    element_id: str | None = None
    description_raw: str
    unit_raw: str | None = None
    quantity: Decimal | None = None
    unit_price_pen: Decimal | None = None
    declared_subtotal_pen: Decimal | None = None
    classification: Classification


# --------------------------------------------------------------------------- #
# 3. Auditoría y Budget Diff
# --------------------------------------------------------------------------- #

AlertType = Literal[
    "duplicate_element",
    "duplicate_charge",
    "quantity_mismatch",
    "unit_mismatch",
    "price_mismatch",
    "arithmetic_error",
    "ghost_item",
    "omission",
    "unsupported_item",
    "mismatch_2d3d",
    "missing_in_3d",
    "missing_in_2d",
    "classification_review",
]


class Alert(BaseModel):
    id: str
    type: AlertType
    severity: Literal["high", "medium", "low"]
    element_id: str | None = None
    element_ids: list[str] = Field(default_factory=list)
    part_code: str | None = None
    norm_reference: str | None = None
    ai_confidence: float | None = None
    ai_evidence: dict | None = None
    requires_engineer_review: bool = False
    estimated_impact_pen: Decimal | None = None
    message: str


class AuditResponse(BaseModel):
    project_id: str
    version: str
    total_cost_pen: Decimal
    delta_vs_previous_pen: Decimal | None = None
    delta_pct: float | None = None
    alerts: list[Alert]
    executive_summary: str


class ElementChange(BaseModel):
    element_id: str
    status: Literal["added", "removed", "modified"]
    category: str
    family_name: str
    level: str | None
    geometry_changes: dict[str, tuple[float | None, float | None]] = Field(default_factory=dict)
    cost_before_pen: Decimal
    cost_after_pen: Decimal
    delta_pen: Decimal


class CodeChange(BaseModel):
    code: str
    name: str
    unit: str
    quantity_before: Decimal
    quantity_after: Decimal
    subtotal_before_pen: Decimal
    subtotal_after_pen: Decimal
    delta_pen: Decimal


class BudgetDiff(BaseModel):
    project_id: str
    from_version: str
    to_version: str
    total_before_pen: Decimal
    total_after_pen: Decimal
    delta_pen: Decimal
    delta_pct: float | None
    element_changes: list[ElementChange]
    code_changes: list[CodeChange]
    executive_summary: str


class ContrastRow(BaseModel):
    code: str
    name: str
    unit: str
    kipubim_quantity: Decimal
    control_quantity: Decimal | None
    kipubim_subtotal_pen: Decimal
    control_subtotal_pen: Decimal | None
    quantity_diff_pct: float | None
    subtotal_diff_pct: float | None
    within_tolerance: bool | None


class ContrastTable(BaseModel):
    project_id: str
    version: str
    tolerance_pct: float
    rows: list[ContrastRow]
    kipubim_total_pen: Decimal
    control_total_pen: Decimal
    total_diff_pct: float | None
    unmatched_control_rows: list[PreliminaryLine]
    assumptions: list[str]


# --------------------------------------------------------------------------- #
# Proyectos (un entorno separado por edificio)
# --------------------------------------------------------------------------- #

PROJECT_ID_PATTERN = r"^[a-z0-9][a-z0-9-]{1,62}$"


class ProjectCreate(BaseModel):
    project_id: str = Field(pattern=PROJECT_ID_PATTERN)
    name: str = Field(min_length=1, max_length=120)
    description: str = ""


class ProjectSummary(BaseModel):
    project_id: str
    name: str
    description: str = ""
    created_at: str
    updated_at: str
    versions: list[str]
    latest_total_pen: Decimal | None = None
    cad_levels: list[str] = Field(default_factory=list)
    has_preliminary: bool = False
    has_control: bool = False


# --------------------------------------------------------------------------- #
# 5. Escenarios (Ingeniería de valor) y datos del equipo
# --------------------------------------------------------------------------- #

ALL_CODES = "TODAS"
PriceComponent = Literal["unit_price", "mano_obra_pen", "materiales_pen", "equipos_pen"]


class Scenario(BaseModel):
    """Escenario what-if. Se aplica sobre los precios del catálogo; la IA no interviene."""

    id: str
    name: str
    kind: Literal["price_change", "alternative"]
    part_code: str  # código del catálogo o "TODAS"
    component: PriceComponent | None = None
    change_pct: float | None = None
    alternative_code: str | None = None
    assumption: str = ""
    source: str = ""


class ScenarioLine(BaseModel):
    code: str
    name: str
    unit: str
    quantity: Decimal
    unit_price_before_pen: Decimal
    unit_price_after_pen: Decimal
    subtotal_before_pen: Decimal
    subtotal_after_pen: Decimal
    delta_pen: Decimal
    labor_hours_before: float
    labor_hours_after: float
    waste_quantity_before: float
    waste_quantity_after: float
    replaced_by: str | None = None


class ScenarioResult(BaseModel):
    scenario: Scenario
    project_id: str
    version: str
    total_before_pen: Decimal
    total_after_pen: Decimal
    delta_pen: Decimal
    delta_pct: float | None
    labor_hours_before: float
    labor_hours_after: float
    crew_days_before: float
    crew_days_after: float
    lines: list[ScenarioLine]
    warnings: list[str] = Field(default_factory=list)
    assumptions: list[str] = Field(default_factory=list)


class Kpi(BaseModel):
    name: str
    measures: str
    how: str
    unit: str | None = None
    source: str


class Assumption(BaseModel):
    name: str
    value: float
    unit: str
    source: str


class SeededError(BaseModel):
    """Error sembrado a propósito y la respuesta esperada (se usa como prueba automática)."""

    id: str
    version: str
    type: str
    where: str
    element_id: str | None = None
    layer: str | None = None
    part_code: str | None = None
    description: str
    expected: str
    expected_impact_pen: Decimal | None = None
    calculation: str | None = None


class LabeledDescription(BaseModel):
    description: str
    unit: str | None = None
    code: str


class TeamData(BaseModel):
    """Todo lo que el equipo llena en el Google Sheets, ya convertido y validado."""

    source_file: str
    catalog: list[APU] = Field(default_factory=list)
    labeled_descriptions: list[LabeledDescription] = Field(default_factory=list)
    scenarios: list[Scenario] = Field(default_factory=list)
    kpis: list[Kpi] = Field(default_factory=list)
    no_bim_assumptions: list[Assumption] = Field(default_factory=list)
    seeded_errors: list[SeededError] = Field(default_factory=list)


class NoBimEstimate(BaseModel):
    """Costo de corregir en obra lo que la auditoría detectó antes de construir."""

    project_id: str
    version: str
    detected_impact_pen: Decimal
    alerts_counted: int
    rework_factor: float | None
    cost_in_field_pen: Decimal | None
    savings_pen: Decimal | None
    assumptions: list[str]
