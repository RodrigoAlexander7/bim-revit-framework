"""Estado de proyectos, persistencia y orquestación motor + auditoría + diff + escenarios.

Cada proyecto es un entorno separado (sus versiones, su plano 2D, sus Excel). El servicio
guarda las **entradas** en disco (``store.py``) y recalcula los resultados con el motor
determinista; si se reinicia el servidor, nada se pierde.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import UTC, datetime
from decimal import Decimal

from ..domain.audit import Auditor
from ..domain.catalog import Catalog
from ..domain.classifier import PartidaClassifier
from ..domain.diff import audit_summary, budget_diff, contrast_table
from ..domain.engine import CostEngine
from ..domain.exam import ExamResult, run_exam
from ..domain.models import (
    Alert,
    AuditResponse,
    BudgetDiff,
    Classification,
    ContrastTable,
    ModelBudget,
    NoBimEstimate,
    PreliminaryLine,
    ProjectCreate,
    ProjectSummary,
    Scenario,
    ScenarioResult,
    SyncPayload,
    TeamData,
)
from ..domain.phases import PhaseScheduleItem, PhasesReport, build_phases_report
from ..domain.preliminary import CONTROL_SHEET, PRELIMINARY_SHEET, classify_rows
from ..domain.risk import RiskReport, run_risk_simulation
from ..domain.scenarios import evaluate, no_bim_estimate
from .ports import BudgetReader, ProjectRepository


class NotFound(KeyError):
    pass


class Conflict(ValueError):
    pass


def _now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


@dataclass
class ProjectState:
    project_id: str
    name: str = ""
    description: str = ""
    created_at: str = field(default_factory=_now)
    updated_at: str = field(default_factory=_now)
    versions: dict[str, SyncPayload] = field(default_factory=dict)
    budgets: dict[str, ModelBudget] = field(default_factory=dict)
    order: list[str] = field(default_factory=list)
    cad: SyncPayload | None = None
    preliminary: list[PreliminaryLine] | None = None
    control: list[PreliminaryLine] | None = None
    preliminary_xlsx: bytes | None = None
    control_xlsx: bytes | None = None
    # fila del Excel preliminar → código confirmado por el ingeniero
    confirmations: dict[int, str] = field(default_factory=dict)
    # cronograma personalizado de fases (Gantt)
    schedule: list[dict] = field(default_factory=list)

    def latest(self) -> str:
        if not self.order:
            raise NotFound(f"el proyecto {self.project_id} no tiene versiones BIM sincronizadas")
        return self.order[-1]

    def previous(self, version: str) -> str | None:
        i = self.order.index(version)
        return self.order[i - 1] if i > 0 else None

    def meta(self) -> dict:
        return {"project_id": self.project_id, "name": self.name or self.project_id,
                "description": self.description, "created_at": self.created_at,
                "updated_at": self.updated_at, "order": self.order,
                "confirmations": {str(k): v for k, v in self.confirmations.items()},
                "schedule": self.schedule}

    def summary(self) -> ProjectSummary:
        latest = self.budgets[self.order[-1]].total_cost_pen if self.order else None
        levels = sorted({e.level for e in self.cad.elements if e.level}) if self.cad else []
        return ProjectSummary(
            project_id=self.project_id, name=self.name or self.project_id,
            description=self.description, created_at=self.created_at,
            updated_at=self.updated_at, versions=list(self.order), latest_total_pen=latest,
            cad_levels=levels, has_preliminary=self.preliminary is not None,
            has_control=self.control is not None,
        )


class KipuService:
    """Fachada de casos de uso. Recibe sus dependencias por constructor (inyección)."""

    def __init__(
        self,
        catalog: Catalog,
        budget_reader: BudgetReader,
        classifier: PartidaClassifier | None = None,
        store: ProjectRepository | None = None,
        team: TeamData | None = None,
    ):
        self.store = store
        self.team = team
        self.budget_reader = budget_reader
        self.projects: dict[str, ProjectState] = {}
        self._set_catalog(catalog, classifier)
        if store:
            for pid in store.list_ids():
                self._load(pid)

    # -- catálogo ------------------------------------------------------------ #

    def _set_catalog(self, catalog: Catalog, classifier: PartidaClassifier | None = None) -> None:
        self.catalog = catalog
        self.classifier = classifier or PartidaClassifier(catalog)
        self.engine = CostEngine(catalog, self.classifier)
        self.auditor = Auditor(catalog, self.classifier)

    def replace_catalog(self, catalog: Catalog, team: TeamData | None = None) -> None:
        """Nuevo catálogo (libro del equipo): se recalculan todos los proyectos."""
        self._set_catalog(catalog)
        if team is not None:
            self.team = team
        for state in self.projects.values():
            self._recompute(state)

    def apply_team_data(self, team: TeamData, catalog: Catalog | None, workbook: bytes,
                        project_id: str | None = None) -> dict:
        """Caso de uso «cargar el libro del equipo» (ya validado y convertido).

        Reemplaza el catálogo (si trae partidas), guarda escenarios, KPIs y errores
        sembrados y, si se indica un proyecto, carga sus presupuestos de control y
        preliminar desde las pestañas del mismo libro.
        """
        loaded = {"apus": len(team.catalog), "scenarios": len(team.scenarios),
                  "labeled_descriptions": len(team.labeled_descriptions),
                  "seeded_errors": len(team.seeded_errors)}
        team = team.model_copy(update={"catalog": []})
        if catalog is not None:
            self.replace_catalog(catalog, team)
        else:
            self.team = team
        if project_id:
            n_control = n_prelim = 0
            if self.has_budget_rows(workbook, CONTROL_SHEET):
                n_control = len(self.load_control(project_id, workbook))
            if self.has_budget_rows(workbook, PRELIMINARY_SHEET):
                n_prelim = len(self.load_preliminary(project_id, workbook))
            loaded |= {"control_lines": n_control, "preliminary_lines": n_prelim}
        return loaded

    def _recompute(self, state: ProjectState) -> None:
        state.budgets = {v: self.engine.build_budget(state.versions[v]) for v in state.order}
        if state.preliminary_xlsx:
            state.preliminary = self._classify(state.preliminary_xlsx, PRELIMINARY_SHEET)
            self._apply_confirmations(state)
        if state.control_xlsx:
            state.control = self._classify(state.control_xlsx, CONTROL_SHEET)

    def _classify(self, data: bytes, sheet: str) -> list[PreliminaryLine]:
        return classify_rows(self.budget_reader.read(data, sheet), self.classifier)

    def has_budget_rows(self, data: bytes, sheet: str) -> bool:
        return bool(self.budget_reader.read(data, sheet))

    # -- persistencia -------------------------------------------------------- #

    def _load(self, project_id: str) -> None:
        sp = self.store.load(project_id)
        m = sp.meta
        state = ProjectState(
            project_id=project_id, name=m.get("name", project_id),
            description=m.get("description", ""), created_at=m.get("created_at", _now()),
            updated_at=m.get("updated_at", _now()),
            order=[v for v in m.get("order", []) if v in sp.versions],
            versions=sp.versions, cad=sp.cad,
            preliminary_xlsx=sp.preliminary_xlsx, control_xlsx=sp.control_xlsx,
            confirmations={int(k): v for k, v in m.get("confirmations", {}).items()},
            schedule=list(m.get("schedule", [])),
        )
        self._recompute(state)
        self.projects[project_id] = state

    def _touch(self, state: ProjectState) -> None:
        state.updated_at = _now()
        if self.store:
            self.store.save_meta(state.project_id, state.meta())

    # -- proyectos ----------------------------------------------------------- #

    def list_projects(self) -> list[ProjectSummary]:
        return sorted((s.summary() for s in self.projects.values()),
                      key=lambda p: p.updated_at, reverse=True)

    def create_project(self, body: ProjectCreate) -> ProjectSummary:
        if body.project_id in self.projects:
            raise Conflict(f"ya existe un proyecto con id {body.project_id!r}")
        state = ProjectState(body.project_id, name=body.name, description=body.description)
        self.projects[body.project_id] = state
        self._touch(state)
        return state.summary()

    def delete_project(self, project_id: str) -> None:
        self.project(project_id)
        del self.projects[project_id]
        if self.store:
            self.store.delete(project_id)

    def project(self, project_id: str, create: bool = False) -> ProjectState:
        if project_id not in self.projects:
            if not create:
                raise NotFound(f"proyecto {project_id!r} no existe")
            self.projects[project_id] = ProjectState(project_id, name=project_id)
            self._touch(self.projects[project_id])
        return self.projects[project_id]

    def _version(self, state: ProjectState, version: str | None) -> str:
        version = version or state.latest()
        if version not in state.budgets:
            raise NotFound(f"versión {version!r} no existe en {state.project_id}")
        return version

    # -- entradas ------------------------------------------------------------ #

    def sync(self, payload: SyncPayload, merge: bool = False) -> ModelBudget | None:
        """Guarda la versión. Un payload solo con elementos CAD se guarda como plano 2D.

        Si ``merge=True`` y la versión ya existe, federa (combina) ambas disciplinas en la
        misma versión: re-sincronizar elementos con el mismo ``global_id`` los actualiza, y si
        dos archivos Revit distintos comparten ``element_id`` se evita la colisión sufijando el id.
        """
        state = self.project(payload.project_id, create=True)
        if payload.elements and all(e.source_type == "cad_2d" for e in payload.elements):
            self.add_cad(payload)
            return None
        if merge and payload.version in state.versions:
            existing = state.versions[payload.version]
            incoming_gids = {e.global_id for e in payload.elements if e.global_id}
            # Si re-sincronizan el mismo .rvt (mismos global_id), reemplaza esos elementos
            kept = [
                e for e in existing.elements
                if not (e.global_id and e.global_id in incoming_gids)
            ]
            used_ids = {e.element_id for e in kept}
            merged_incoming = []
            for e in payload.elements:
                eid = e.element_id
                if eid in used_ids:
                    n = 2
                    while f"{eid}-{n}" in used_ids:
                        n += 1
                    eid = f"{eid}-{n}"
                    merged_incoming.append(e.model_copy(update={"element_id": eid}))
                else:
                    merged_incoming.append(e)
                used_ids.add(eid)
            src = existing.source if existing.source == payload.source else f"{existing.source}+{payload.source}"
            payload = SyncPayload(
                project_id=payload.project_id,
                version=payload.version,
                source=src,
                timestamp=payload.timestamp or _now(),
                elements=kept + merged_incoming,
            )
        budget = self.engine.build_budget(payload)
        if payload.version not in state.versions:
            state.order.append(payload.version)
        state.versions[payload.version] = payload
        state.budgets[payload.version] = budget
        if self.store:
            self.store.save_version(payload)
        self._touch(state)
        return budget

    def add_cad(self, payload: SyncPayload) -> SyncPayload:
        """Acumula el plano 2D por nivel: subir el DXF de un nivel reemplaza solo ese nivel."""
        state = self.project(payload.project_id, create=True)
        levels = {e.level for e in payload.elements}
        kept = [e for e in (state.cad.elements if state.cad else []) if e.level not in levels]
        state.cad = SyncPayload(project_id=payload.project_id, version=payload.version,
                                source=payload.source, timestamp=payload.timestamp or _now(),
                                elements=kept + list(payload.elements))
        if self.store:
            self.store.save_cad(state.cad)
        self._touch(state)
        return state.cad

    def load_preliminary(self, project_id: str, data: bytes) -> list[PreliminaryLine]:
        state = self.project(project_id, create=True)
        lines = self._classify(data, PRELIMINARY_SHEET)
        state.preliminary, state.preliminary_xlsx, state.confirmations = lines, data, {}
        if self.store:
            self.store.save_excel(project_id, "preliminary", data)
        self._touch(state)
        return state.preliminary

    def load_control(self, project_id: str, data: bytes) -> list[PreliminaryLine]:
        state = self.project(project_id, create=True)
        state.control, state.control_xlsx = self._classify(data, CONTROL_SHEET), data
        if self.store:
            self.store.save_excel(project_id, "control", data)
        self._touch(state)
        return state.control

    def confirm_preliminary(self, project_id: str, row: int, code: str) -> PreliminaryLine:
        """El ingeniero confirma o corrige la partida de una fila del Excel (human-in-the-loop)."""
        state = self.project(project_id)
        self.catalog.get(code)
        line = next((ln for ln in state.preliminary or [] if ln.row == row), None)
        if line is None:
            raise NotFound(f"fila {row} no existe en el presupuesto preliminar")
        state.confirmations[row] = code
        self._apply_confirmations(state)
        self._touch(state)
        return line

    def _apply_confirmations(self, state: ProjectState) -> None:
        for line in state.preliminary or []:
            code = state.confirmations.get(line.row)
            if code is None or code not in self.catalog.apus:
                continue
            apu = self.catalog.apus[code]
            c = line.classification
            line.classification = Classification(
                code=apu.code, name=apu.name, confidence=c.confidence,
                requires_engineer_review=False, status="confirmed", evidence=c.evidence,
            )

    # -- salidas ------------------------------------------------------------- #

    def summary(self, project_id: str) -> ProjectSummary:
        return self.project(project_id).summary()

    def budget(self, project_id: str, version: str | None = None) -> ModelBudget:
        state = self.project(project_id)
        return state.budgets[self._version(state, version)]

    def payload(self, project_id: str, version: str | None = None) -> SyncPayload:
        state = self.project(project_id)
        return state.versions[self._version(state, version)]

    def cad(self, project_id: str) -> SyncPayload:
        state = self.project(project_id)
        if state.cad is None:
            raise NotFound("el proyecto no tiene plano 2D cargado")
        return state.cad

    def preliminary(self, project_id: str) -> list[PreliminaryLine]:
        state = self.project(project_id)
        if state.preliminary is None:
            raise NotFound("no se cargó el presupuesto preliminar")
        return state.preliminary

    def control(self, project_id: str) -> list[PreliminaryLine]:
        state = self.project(project_id)
        if state.control is None:
            raise NotFound("no se cargó el presupuesto de control (Excel/S10)")
        return state.control

    def excel_bytes(self, project_id: str, kind: str) -> bytes:
        state = self.project(project_id)
        data = state.preliminary_xlsx if kind == "preliminary" else state.control_xlsx
        if not data:
            label = "preliminar" if kind == "preliminary" else "de control"
            raise NotFound(f"no hay archivo Excel {label} guardado en el proyecto")
        return data

    def inputs_overview(self, project_id: str) -> dict:
        state = self.project(project_id)
        versions = []
        for v in state.order:
            p = state.versions[v]
            b = state.budgets[v]
            versions.append({
                "version": v,
                "source": p.source,
                "timestamp": p.timestamp,
                "elements": len(p.elements),
                "lines": len(b.lines),
                "unassigned": len(b.unassigned),
                "total_cost_pen": str(b.total_cost_pen),
            })

        cad_levels: dict[str, int] = {}
        if state.cad:
            for el in state.cad.elements:
                lvl = el.level or "Sin nivel"
                cad_levels[lvl] = cad_levels.get(lvl, 0) + 1

        prelim = state.preliminary or []
        prelim_counts = {"accepted": 0, "confirmed": 0, "review": 0, "no_match": 0}
        for ln in prelim:
            st = ln.classification.status
            if st in prelim_counts:
                prelim_counts[st] += 1

        return {
            "versions": versions,
            "cad": {
                "loaded": state.cad is not None and len(state.cad.elements) > 0,
                "total_elements": len(state.cad.elements) if state.cad else 0,
                "timestamp": state.cad.timestamp if state.cad else None,
                "levels": [
                    {"level": lvl, "elements": cnt}
                    for lvl, cnt in sorted(cad_levels.items())
                ],
            },
            "preliminary": {
                "loaded": state.preliminary is not None,
                "rows": len(prelim),
                **prelim_counts,
                "has_file": state.preliminary_xlsx is not None,
            },
            "control": {
                "loaded": state.control is not None,
                "rows": len(state.control or []),
                "has_file": state.control_xlsx is not None,
            },
            "team": {
                "loaded": self.team is not None,
                "source_file": self.team.source_file if self.team else None,
                "catalog_source": self.catalog.source_file,
                "apus": len(self.catalog.apus),
                "scenarios": len(self.team.scenarios) if self.team else 0,
                "seeded_errors": len(self.team.seeded_errors) if self.team else 0,
                "labeled_descriptions": len(self.team.labeled_descriptions) if self.team else 0,
            },
        }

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

    # -- escenarios y autoevaluación ---------------------------------------- #

    def team_scenarios(self) -> list[Scenario]:
        return list(self.team.scenarios) if self.team else []

    def scenario(self, project_id: str, scenario: Scenario, version: str | None = None,
                 crew_size: int = 8) -> ScenarioResult:
        return evaluate(self.budget(project_id, version), self.catalog, scenario, crew_size)

    def scenarios(self, project_id: str, version: str | None = None,
                  crew_size: int = 8) -> list[ScenarioResult]:
        budget = self.budget(project_id, version)
        return [evaluate(budget, self.catalog, s, crew_size) for s in self.team_scenarios()]

    def no_bim(self, project_id: str, version: str | None = None,
               rework_factor: float | None = None) -> NoBimEstimate:
        return no_bim_estimate(self.audit(project_id, version), rework_factor)

    def exam(self, project_id: str, version: str | None = None) -> ExamResult:
        seeded = self.team.seeded_errors if self.team else []
        return run_exam(self.audit(project_id, version), seeded)

    def latest_total(self, project_id: str) -> Decimal | None:
        return self.project(project_id).summary().latest_total_pen

    def preliminary_audit(self, project_id: str) -> list[Alert]:
        return self.auditor.audit_preliminary_only(self.preliminary(project_id))

    def phases(
        self,
        project_id: str,
        version: str | None = None,
        gg_pct: float = 10.0,
        utility_pct: float = 8.0,
        igv_pct: float = 18.0,
    ) -> PhasesReport:
        state = self.project(project_id)
        budget = self.budget(project_id, version)
        sched = [PhaseScheduleItem.model_validate(s) for s in state.schedule] if state.schedule else None
        return build_phases_report(budget, sched, gg_pct=gg_pct, utility_pct=utility_pct, igv_pct=igv_pct)

    def save_schedule(
        self,
        project_id: str,
        schedule: list[PhaseScheduleItem],
        version: str | None = None,
        gg_pct: float = 10.0,
        utility_pct: float = 8.0,
        igv_pct: float = 18.0,
    ) -> PhasesReport:
        state = self.project(project_id)
        state.schedule = [item.model_dump(mode="json") for item in schedule]
        self._touch(state)
        return self.phases(project_id, version, gg_pct=gg_pct, utility_pct=utility_pct, igv_pct=igv_pct)

    def risk(
        self,
        project_id: str,
        version: str | None = None,
        region: str = "arequipa",
        usd_pen_rate: float = 3.75,
        usd_source: str = "referencia_local",
        iterations: int = 1000,
        gg_pct: float = 10.0,
        utility_pct: float = 8.0,
        igv_pct: float = 18.0,
    ) -> RiskReport:
        budget = self.budget(project_id, version)
        return run_risk_simulation(
            budget,
            region=region,
            usd_pen_rate=usd_pen_rate,
            usd_source=usd_source,
            iterations=iterations,
            gg_pct=gg_pct,
            utility_pct=utility_pct,
            igv_pct=igv_pct,
        )
