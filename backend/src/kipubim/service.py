"""Estado de proyectos en memoria y orquestación motor + auditoría + diff."""

from __future__ import annotations

from dataclasses import dataclass, field

from .audit import Auditor
from .catalog import Catalog
from .classifier import PartidaClassifier
from .diff import audit_summary, budget_diff, contrast_table
from .engine import CostEngine
from .excel import CONTROL_SHEET, PRELIMINARY_SHEET, classify_budget
from .models import (
    AuditResponse,
    BudgetDiff,
    Classification,
    ContrastTable,
    ModelBudget,
    PreliminaryLine,
    SyncPayload,
)


class NotFound(KeyError):
    pass


@dataclass
class ProjectState:
    project_id: str
    versions: dict[str, SyncPayload] = field(default_factory=dict)
    budgets: dict[str, ModelBudget] = field(default_factory=dict)
    order: list[str] = field(default_factory=list)
    cad: SyncPayload | None = None
    preliminary: list[PreliminaryLine] | None = None
    control: list[PreliminaryLine] | None = None

    def latest(self) -> str:
        if not self.order:
            raise NotFound(f"el proyecto {self.project_id} no tiene versiones BIM sincronizadas")
        return self.order[-1]

    def previous(self, version: str) -> str | None:
        i = self.order.index(version)
        return self.order[i - 1] if i > 0 else None


class KipuService:
    def __init__(self, catalog: Catalog, classifier: PartidaClassifier | None = None):
        self.catalog = catalog
        self.classifier = classifier or PartidaClassifier(catalog)
        self.engine = CostEngine(catalog, self.classifier)
        self.auditor = Auditor(catalog, self.classifier)
        self.projects: dict[str, ProjectState] = {}

    def project(self, project_id: str, create: bool = False) -> ProjectState:
        if project_id not in self.projects:
            if not create:
                raise NotFound(f"proyecto {project_id!r} no existe")
            self.projects[project_id] = ProjectState(project_id)
        return self.projects[project_id]

    def _version(self, state: ProjectState, version: str | None) -> str:
        version = version or state.latest()
        if version not in state.budgets:
            raise NotFound(f"versión {version!r} no existe en {state.project_id}")
        return version

    # -- entradas ------------------------------------------------------------ #

    def sync(self, payload: SyncPayload) -> ModelBudget | None:
        """Guarda la versión. Un payload solo con elementos CAD se guarda como plano 2D."""
        state = self.project(payload.project_id, create=True)
        if payload.elements and all(e.source_type == "cad_2d" for e in payload.elements):
            state.cad = payload
            return None
        budget = self.engine.build_budget(payload)
        if payload.version not in state.versions:
            state.order.append(payload.version)
        state.versions[payload.version] = payload
        state.budgets[payload.version] = budget
        return budget

    def load_preliminary(self, project_id: str, data: bytes) -> list[PreliminaryLine]:
        state = self.project(project_id, create=True)
        state.preliminary = classify_budget(data, self.classifier, PRELIMINARY_SHEET)
        return state.preliminary

    def load_control(self, project_id: str, data: bytes) -> list[PreliminaryLine]:
        state = self.project(project_id, create=True)
        state.control = classify_budget(data, self.classifier, CONTROL_SHEET)
        return state.control

    def confirm_preliminary(self, project_id: str, row: int, code: str) -> PreliminaryLine:
        """El ingeniero confirma o corrige la partida de una fila del Excel (human-in-the-loop)."""
        state = self.project(project_id)
        apu = self.catalog.get(code)
        for line in state.preliminary or []:
            if line.row == row:
                c = line.classification
                line.classification = Classification(
                    code=apu.code,
                    name=apu.name,
                    confidence=c.confidence,
                    requires_engineer_review=False,
                    status="confirmed",
                    evidence=c.evidence,
                )
                return line
        raise NotFound(f"fila {row} no existe en el presupuesto preliminar")

    # -- salidas ------------------------------------------------------------- #

    def budget(self, project_id: str, version: str | None = None) -> ModelBudget:
        state = self.project(project_id)
        return state.budgets[self._version(state, version)]

    def diff(self, project_id: str, from_v: str | None = None, to_v: str | None = None) -> BudgetDiff:
        state = self.project(project_id)
        to_v = self._version(state, to_v)
        from_v = from_v or state.previous(to_v)
        if from_v is None:
            raise NotFound("se necesitan al menos dos versiones para el Budget Diff")
        from_v = self._version(state, from_v)
        return budget_diff(
            state.versions[from_v], state.budgets[from_v],
            state.versions[to_v], state.budgets[to_v], self.catalog,
        )

    def audit(self, project_id: str, version: str | None = None) -> AuditResponse:
        state = self.project(project_id)
        version = self._version(state, version)
        budget = state.budgets[version]
        alerts = self.auditor.run(state.versions[version], budget, state.preliminary, state.cad)
        diff = None
        if state.previous(version):
            diff = self.diff(project_id, state.previous(version), version)
        return AuditResponse(
            project_id=project_id,
            version=version,
            total_cost_pen=budget.total_cost_pen,
            delta_vs_previous_pen=diff.delta_pen if diff else None,
            delta_pct=diff.delta_pct if diff else None,
            alerts=alerts,
            executive_summary=audit_summary(budget, alerts, diff),
        )

    def contrast(self, project_id: str, version: str | None = None, tolerance_pct: float = 2.0) -> ContrastTable:
        state = self.project(project_id)
        if state.control is None:
            raise NotFound("no se cargó el presupuesto de control (Excel/S10)")
        return contrast_table(self.budget(project_id, version), state.control, self.catalog, tolerance_pct)
