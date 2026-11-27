"""API FastAPI de KipuBIM 5D.

    uv run uvicorn kipubim.api:app --reload

Un solo proceso sirve la API (``/api/v1``), el WebSocket de tiempo real (``/ws/{proyecto}``)
y, si existe ``web/build``, la Web App. Así la demo se levanta con un único comando.

WebSocket: el plugin de Revit, el de AutoCAD y la Web App se conectan a
``/ws/{project_id}?client=revit|autocad|web``. El backend reenvía:
* ``highlight_elements`` (docs/arq/contrato-datos.md §4) al pulsar una alerta;
* ``project_updated`` cuando llega una sincronización (la web se actualiza sola).
"""

from __future__ import annotations

import asyncio
import io
from collections import defaultdict
from pathlib import Path

from fastapi import (
    FastAPI,
    File,
    Form,
    HTTPException,
    Query,
    Request,
    UploadFile,
    WebSocket,
    WebSocketDisconnect,
)
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from pydantic import BaseModel, Field

from .ai.client import GeminiClient
from .ai.narrative import AIText, Narrator, SecondOpinion
from .catalog import CatalogError, load_catalog
from .datos.convertir import DatosInvalidos, convertir
from .dxf import read_dxf
from .evaluation import LabeledExample, evaluate_classifier, load_labeled
from .excel import ExcelFormatError
from .models import (
    APU,
    ProjectCreate,
    ProjectSummary,
    Scenario,
    SyncPayload,
    TeamData,
)
from .scenarios import ScenarioError
from .service import Conflict, KipuService, NotFound
from .settings import Settings, get_settings
from .store import ProjectStore, StoreError

MAX_UPLOAD_BYTES = 25 * 1024 * 1024


# --------------------------------------------------------------------------- #
# Tiempo real
# --------------------------------------------------------------------------- #


class Hub:
    """Clientes WebSocket por proyecto, con su tipo (revit, autocad, web)."""

    def __init__(self) -> None:
        self.clients: dict[str, dict[WebSocket, str]] = defaultdict(dict)

    def counts(self, project_id: str) -> dict[str, int]:
        out: dict[str, int] = defaultdict(int)
        for kind in self.clients[project_id].values():
            out[kind] += 1
        return dict(out)

    async def broadcast(self, project_id: str, event: dict, only: set[str] | None = None) -> int:
        delivered = 0
        for ws, kind in list(self.clients[project_id].items()):
            if only and kind not in only:
                continue
            try:
                await ws.send_json(event)
                delivered += 1
            except Exception:  # cliente caído
                self.clients[project_id].pop(ws, None)
        return delivered


class HighlightBody(BaseModel):
    element_ids: list[str]
    color_rgb: tuple[int, int, int] = (220, 38, 38)
    zoom_to_fit: bool = True


class HighlightResult(BaseModel):
    delivered_to: int
    event: dict = Field(default_factory=dict)


class ConfirmBody(BaseModel):
    code: str


class ScenarioBody(BaseModel):
    scenario: Scenario
    version: str | None = None
    crew_size: int = Field(default=8, ge=1, le=200)


# --------------------------------------------------------------------------- #
# Construcción del servicio
# --------------------------------------------------------------------------- #


def build_service(settings: Settings) -> KipuService:
    store = ProjectStore(settings.data_dir)
    team = None
    catalog_path = settings.catalog_path
    if store.team_catalog_path():
        catalog_path = store.team_catalog_path()
        if raw := store.team_data_json():
            team = TeamData.model_validate_json(raw)
    return KipuService(load_catalog(catalog_path), store=store, team=team)


def build_narrator(settings: Settings, store: ProjectStore | None) -> Narrator:
    if not settings.ai_enabled:
        return Narrator(None)
    return Narrator(GeminiClient(
        settings.gemini_api_key, settings.gemini_model, base_url=settings.gemini_base_url,
        timeout_s=settings.gemini_timeout_s, cache_dir=store.ai_cache_dir if store else None))


async def _read(file: UploadFile) -> bytes:
    data = await file.read(MAX_UPLOAD_BYTES + 1)
    if len(data) > MAX_UPLOAD_BYTES:
        raise HTTPException(413, "archivo demasiado grande (máximo 25 MB)")
    return data


# --------------------------------------------------------------------------- #
# App
# --------------------------------------------------------------------------- #


def create_app(service: KipuService, narrator: Narrator, settings: Settings) -> FastAPI:
    app = FastAPI(title="KipuBIM 5D", version="1.0.0",
                  description="Auditoría presupuestal BIM 5D con motor determinista.")
    app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"],
                       allow_headers=["*"])
    app.state.service, app.state.narrator, app.state.hub = service, narrator, Hub()
    hub: Hub = app.state.hub

    @app.exception_handler(NotFound)
    async def _nf(_: Request, exc: NotFound):
        return JSONResponse({"detail": str(exc).strip("'\"")}, status_code=404)

    @app.exception_handler(Conflict)
    async def _cf(_: Request, exc: Conflict):
        return JSONResponse({"detail": str(exc)}, status_code=409)

    for err in (CatalogError, ExcelFormatError, ScenarioError, StoreError):
        @app.exception_handler(err)
        async def _unprocessable(_: Request, exc: Exception):
            return JSONResponse({"detail": str(exc)}, status_code=422)

    @app.exception_handler(DatosInvalidos)
    async def _di(_: Request, exc: DatosInvalidos):
        return JSONResponse({"detail": str(exc), "report": exc.reporte.como_dict()},
                            status_code=422)

    api = "/api/v1"

    # -- sistema ------------------------------------------------------------ #

    @app.get("/health")
    def health() -> dict:
        return {"status": "ok", "catalog": service.catalog.source_file,
                "apus": len(service.catalog.apus), "team_data": service.team is not None,
                "ai": {"enabled": narrator.generator is not None, "model": narrator.model},
                "projects": len(service.projects)}

    @app.get(f"{api}/catalog", response_model=list[APU])
    def catalog() -> list[APU]:
        return list(service.catalog.apus.values())

    @app.get(f"{api}/ai/status")
    def ai_status() -> dict:
        return {"enabled": narrator.generator is not None, "model": narrator.model,
                "configured_model": settings.gemini_model}

    # -- datos del equipo (Google Sheets → .xlsx) ---------------------------- #

    @app.post(f"{api}/team-data")
    async def upload_team_data(file: UploadFile = File(...), project_id: str | None = None):
        data = await _read(file)
        team, report = convertir(io.BytesIO(data), file.filename)
        store = service.store
        loaded: dict = {"apus": len(team.catalog), "scenarios": len(team.scenarios),
                        "labeled_descriptions": len(team.labeled_descriptions),
                        "seeded_errors": len(team.seeded_errors)}
        if team.catalog:
            catalog_json = '{"apus": [' + ",".join(
                a.model_dump_json(exclude_none=True) for a in team.catalog) + "]}"
            team_json = team.model_dump_json(exclude={"catalog"})
            if store:
                store.save_team(data, catalog_json, team_json)
                new_catalog = load_catalog(store.team_catalog_path())
            else:
                tmp = Path(settings.data_dir) / "team_catalog.json"
                tmp.parent.mkdir(parents=True, exist_ok=True)
                tmp.write_text(catalog_json, "utf-8")
                new_catalog = load_catalog(tmp)
            service.replace_catalog(new_catalog, team.model_copy(update={"catalog": []}))
        if project_id:
            control = service._classify(data, "Presupuesto control")
            prelim = service._classify(data, "Presupuesto preliminar")
            if control:
                service.load_control(project_id, data)
            if prelim:
                service.load_preliminary(project_id, data)
            loaded |= {"control_lines": len(control), "preliminary_lines": len(prelim)}
            await hub.broadcast(project_id, {"action": "project_updated"}, only={"web"})
        return {"report": report.como_dict(), "loaded": loaded}

    @app.get(f"{api}/team-data")
    def team_data() -> dict:
        t = service.team
        if t is None:
            return {"loaded": False}
        return {"loaded": True, **t.model_dump(mode="json", exclude={"catalog"})}

    @app.get(f"{api}/classifier/evaluation")
    def classifier_evaluation() -> dict:
        team = service.team
        if team and team.labeled_descriptions:
            examples = [LabeledExample(d.description, d.unit, d.code)
                        for d in team.labeled_descriptions]
            result = evaluate_classifier(service.catalog, examples)
            return {"dataset": "equipo", **result}
        from .evaluation import DEFAULT_LABELED
        result = evaluate_classifier(service.catalog, load_labeled(DEFAULT_LABELED)) \
            if service.catalog.source_file.endswith("sample.json") else None
        return {"dataset": "ejemplo", "warning": "Set de ejemplo: la cifra no vale para el "
                "jurado; carga Descripciones reales en el libro del equipo.", **(result or {})}

    # -- proyectos ----------------------------------------------------------- #

    @app.get(f"{api}/projects", response_model=list[ProjectSummary])
    def list_projects():
        return service.list_projects()

    @app.post(f"{api}/projects", response_model=ProjectSummary, status_code=201)
    def create_project(body: ProjectCreate):
        return service.create_project(body)

    @app.get(f"{api}/projects/{{project_id}}", response_model=ProjectSummary)
    def get_project(project_id: str):
        return service.summary(project_id)

    @app.delete(f"{api}/projects/{{project_id}}", status_code=204)
    def delete_project(project_id: str):
        service.delete_project(project_id)

    # -- entradas ------------------------------------------------------------ #

    @app.post(f"{api}/sync")
    async def sync(payload: SyncPayload) -> dict:
        budget = service.sync(payload)
        if budget is None:
            await hub.broadcast(payload.project_id, {"action": "project_updated"}, only={"web"})
            return {"project_id": payload.project_id, "stored_as": "cad_2d",
                    "elements": len(payload.elements)}
        audit = service.audit(payload.project_id, payload.version)
        await hub.broadcast(payload.project_id, {"action": "project_updated",
                                                 "version": payload.version}, only={"web"})
        return {
            "project_id": payload.project_id,
            "version": payload.version,
            "stored_as": "bim_3d",
            "total_cost_pen": budget.total_cost_pen,
            "lines": len(budget.lines),
            "unassigned": len(budget.unassigned),
            "alerts": len(audit.alerts),
            "delta_vs_previous_pen": audit.delta_vs_previous_pen,
            "delta_pct": audit.delta_pct,
        }

    @app.post(f"{api}/projects/{{project_id}}/cad/check")
    async def cad_check(project_id: str, file: UploadFile = File(...),
                        level: str = Form("Nivel 1"), height_m: float = Form(2.8)) -> dict:
        _, report = read_dxf(await _read(file), project_id=project_id, level=level,
                             height_m=height_m, file_name=file.filename)
        return report.as_dict()

    @app.post(f"{api}/projects/{{project_id}}/cad")
    async def upload_cad(
        project_id: str,
        file: UploadFile = File(...),
        level: str = Form("Nivel 1"),
        elevation_m: float = Form(0.0),
        height_m: float = Form(2.8, gt=0, le=20),
        slab_thickness_m: float | None = Form(None),
        strict: bool = Form(True),
    ):
        service.project(project_id)
        payload, report = read_dxf(
            await _read(file), project_id=project_id, level=level, elevation_m=elevation_m,
            height_m=height_m, slab_thickness_m=slab_thickness_m, file_name=file.filename)
        if not payload.elements or (strict and not report.ok):
            return JSONResponse({"detail": "el plano no cumple las reglas; no se cargó",
                                 "report": report.as_dict()}, status_code=422)
        cad = service.add_cad(payload)
        await hub.broadcast(project_id, {"action": "project_updated"}, only={"web"})
        return {"report": report.as_dict(), "stored_elements": len(payload.elements),
                "plan_elements_total": len(cad.elements)}

    @app.post(f"{api}/projects/{{project_id}}/preliminary")
    async def upload_preliminary(project_id: str, file: UploadFile = File(...)):
        lines = service.load_preliminary(project_id, await _read(file))
        await hub.broadcast(project_id, {"action": "project_updated"}, only={"web"})
        return lines

    @app.get(f"{api}/projects/{{project_id}}/preliminary")
    def get_preliminary(project_id: str):
        return service.preliminary(project_id)

    @app.post(f"{api}/projects/{{project_id}}/preliminary/{{row}}/confirm")
    def confirm_preliminary(project_id: str, row: int, body: ConfirmBody):
        return service.confirm_preliminary(project_id, row, body.code)

    @app.post(f"{api}/projects/{{project_id}}/preliminary/{{row}}/second-opinion",
              response_model=SecondOpinion)
    async def second_opinion(project_id: str, row: int):
        line = next((ln for ln in service.preliminary(project_id) if ln.row == row), None)
        if line is None:
            raise NotFound(f"fila {row} no existe en el presupuesto preliminar")
        return await asyncio.to_thread(narrator.second_opinion, line, service.catalog)

    @app.post(f"{api}/projects/{{project_id}}/control")
    async def upload_control(project_id: str, file: UploadFile = File(...)):
        lines = service.load_control(project_id, await _read(file))
        await hub.broadcast(project_id, {"action": "project_updated"}, only={"web"})
        return lines

    # -- salidas ------------------------------------------------------------- #

    @app.get(f"{api}/projects/{{project_id}}/model")
    def model(project_id: str, version: str | None = None):
        return service.payload(project_id, version)

    @app.get(f"{api}/projects/{{project_id}}/cad")
    def cad(project_id: str):
        return service.cad(project_id)

    @app.get(f"{api}/projects/{{project_id}}/budget")
    def budget(project_id: str, version: str | None = None):
        return service.budget(project_id, version)

    @app.get(f"{api}/projects/{{project_id}}/audit")
    def audit(project_id: str, version: str | None = None):
        return service.audit(project_id, version)

    @app.get(f"{api}/projects/{{project_id}}/audit/report", response_model=AIText)
    async def audit_report(project_id: str, version: str | None = None):
        return await asyncio.to_thread(narrator.audit_report, service.audit(project_id, version))

    @app.get(f"{api}/projects/{{project_id}}/diff")
    def diff(project_id: str, from_version: str | None = None, to_version: str | None = None):
        return service.diff(project_id, from_version, to_version)

    @app.get(f"{api}/projects/{{project_id}}/diff/report", response_model=AIText)
    async def diff_report(project_id: str, from_version: str | None = None,
                          to_version: str | None = None):
        d = service.diff(project_id, from_version, to_version)
        return await asyncio.to_thread(narrator.diff_report, d)

    @app.get(f"{api}/projects/{{project_id}}/contrast")
    def contrast(project_id: str, version: str | None = None, tolerance_pct: float = 2.0):
        return service.contrast(project_id, version, tolerance_pct)

    @app.get(f"{api}/projects/{{project_id}}/scenarios")
    def scenarios(project_id: str, version: str | None = None,
                  crew_size: int = Query(8, ge=1, le=200)):
        return service.scenarios(project_id, version, crew_size)

    @app.post(f"{api}/projects/{{project_id}}/scenarios/evaluate")
    def evaluate_scenario(project_id: str, body: ScenarioBody):
        return service.scenario(project_id, body.scenario, body.version, body.crew_size)

    @app.get(f"{api}/projects/{{project_id}}/no-bim")
    def no_bim(project_id: str, version: str | None = None,
               rework_factor: float | None = Query(None, ge=1, le=20)):
        return service.no_bim(project_id, version, rework_factor)

    @app.get(f"{api}/projects/{{project_id}}/exam")
    def exam(project_id: str, version: str | None = None):
        return service.exam(project_id, version)

    # -- resaltado inverso y tiempo real ------------------------------------ #

    @app.get(f"{api}/projects/{{project_id}}/clients")
    def clients(project_id: str) -> dict:
        return hub.counts(project_id)

    @app.post(f"{api}/projects/{{project_id}}/highlight", response_model=HighlightResult)
    async def highlight(project_id: str, body: HighlightBody) -> HighlightResult:
        event = {"action": "highlight_elements", **body.model_dump()}
        delivered = await hub.broadcast(project_id, event, only={"revit", "autocad"})
        return HighlightResult(delivered_to=delivered, event=event)

    @app.websocket("/ws/{project_id}")
    async def ws_endpoint(websocket: WebSocket, project_id: str,
                          client: str = "revit") -> None:
        await websocket.accept()
        kind = client if client in ("revit", "autocad", "web") else "revit"
        hub.clients[project_id][websocket] = kind
        await hub.broadcast(project_id, {"action": "clients_changed"}, only={"web"})
        try:
            while True:
                await websocket.receive_text()  # keep-alive; los clientes no envían datos
        except WebSocketDisconnect:
            pass
        finally:
            hub.clients[project_id].pop(websocket, None)
            await hub.broadcast(project_id, {"action": "clients_changed"}, only={"web"})

    # -- Web App estática (SPA) --------------------------------------------- #

    dist = Path(settings.web_dist)
    if (dist / "index.html").exists():
        @app.get("/{path:path}", include_in_schema=False)
        def spa(path: str):
            target = (dist / path).resolve()
            if path and target.is_file() and dist.resolve() in target.parents:
                return FileResponse(target)
            if path.startswith(("api/", "ws/")):
                raise HTTPException(404)
            return FileResponse(dist / "index.html")

    return app


_settings = get_settings()
service = build_service(_settings)
app = create_app(service, build_narrator(_settings, service.store), _settings)
