"""API FastAPI de KipuBIM 5D.

    uv run kipubim-serve          (o: uv run uvicorn kipubim.interfaces.api:app --reload)

Un solo proceso sirve la API (``/api/v1``), el WebSocket de tiempo real (``/ws/{proyecto}``)
y, si existe ``web/build``, la Web App. Así la demo se levanta con un único comando.

WebSocket: el plugin de Revit, el de AutoCAD y la Web App se conectan a
``/ws/{project_id}?client=revit|autocad|web``. El backend reenvía:
* ``highlight_elements`` (docs/arq/contrato-datos.md §4) al pulsar una alerta;
* ``project_updated`` cuando llega una sincronización (la web se actualiza sola).
"""

from __future__ import annotations

import asyncio
import csv
import io
import math
import xml.etree.ElementTree as ET
from collections import defaultdict
from datetime import datetime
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
from fastapi.responses import FileResponse, JSONResponse, Response
from openpyxl import Workbook, load_workbook
from pydantic import BaseModel, Field

from ..application.narrative import (
    AIText,
    ChatAnswer,
    Narrator,
    SecondOpinion,
    audit_facts,
    diff_facts,
)
from ..application.service import Conflict, KipuService, NotFound
from ..domain.catalog import CatalogError, build_catalog
from ..domain.evaluation import LabeledExample, evaluate_classifier
from ..domain.models import APU, ProjectCreate, ProjectSummary, Scenario, SyncPayload
from ..domain.phases import PhaseScheduleItem, default_schedule
from ..domain.scenarios import ScenarioError
from ..infrastructure.catalog_file import load_catalog
from ..infrastructure.datos.convertir import DatosInvalidos, convertir
from ..infrastructure.dxf import read_dxf
from ..infrastructure.excel import ExcelBudgetReader, ExcelFormatError
from ..infrastructure.expediente import (
    build_expediente_pdf,
    build_expediente_typst,
    build_expediente_xlsx,
)
from ..infrastructure.gemini import GeminiClient
from ..infrastructure.labeled_file import DEFAULT_LABELED, load_labeled
from ..infrastructure.market import get_market_snapshot
from ..infrastructure.norma_rag import NormaRag
from ..infrastructure.settings import Settings, get_settings
from ..infrastructure.store import FileProjectRepository, FileTeamRepository, StoreError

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


class ChatBody(BaseModel):
    question: str = Field(..., min_length=1, max_length=600)
    version: str | None = None


class ScheduleBody(BaseModel):
    schedule: list[PhaseScheduleItem]


def _parse_iso_dt(text: str | None) -> datetime | None:
    if not text:
        return None
    clean = text.strip()
    if len(clean) >= 10:
        try:
            return datetime.fromisoformat(clean[:19])
        except ValueError:
            return None
    return None


def _parse_msproject_xml(data: bytes, version: str | None = None) -> list[PhaseScheduleItem]:
    """Importa un cronograma MS Project XML (p. ej. KipuBIM_5D_Cronograma_Completo.xml)
    y lo proyecta en las 4 fases de compra (F1–F4), respetando V01/V02 si existen."""
    try:
        root = ET.fromstring(data)
    except ET.ParseError as exc:
        raise HTTPException(422, f"XML de cronograma inválido: {exc}") from exc

    def _tag(el: ET.Element, name: str) -> str:
        for child in el:
            if child.tag.rsplit("}", 1)[-1] == name:
                return (child.text or "").strip()
        return ""

    tasks_el = None
    for child in root:
        if child.tag.rsplit("}", 1)[-1] == "Tasks":
            tasks_el = child
            break
    if tasks_el is None:
        raise HTTPException(422, "el XML no contiene un nodo <Tasks> de MS Project")

    raw_tasks = []
    for t in tasks_el:
        if t.tag.rsplit("}", 1)[-1] != "Task":
            continue
        name = _tag(t, "Name")
        wbs = _tag(t, "WBS")
        start = _parse_iso_dt(_tag(t, "Start"))
        finish = _parse_iso_dt(_tag(t, "Finish"))
        if name and start and finish:
            raw_tasks.append({"name": name, "wbs": wbs, "start": start, "finish": finish})
    if not raw_tasks:
        raise HTTPException(422, "el XML no contiene tareas con fechas de inicio y fin válidas")

    # Si el XML trae ramas V01 (WBS 1.*) y V02 (WBS 2.*), elegimos según la versión activa
    has_v1 = any(t["wbs"].startswith("1.") for t in raw_tasks)
    has_v2 = any(t["wbs"].startswith("2.") for t in raw_tasks)
    if has_v1 and has_v2:
        want_v2 = bool(version and any(tok in version.lower() for tok in ("2", "v2", "v02")))
        prefix = "2." if want_v2 else "1."
        filtered = [t for t in raw_tasks if t["wbs"].startswith(prefix)]
        if filtered:
            raw_tasks = filtered

    proj_start = _parse_iso_dt(_tag(root, "StartDate")) or min(t["start"] for t in raw_tasks)
    spans: dict[str, list[tuple[datetime, datetime]]] = {"F1": [], "F2": [], "F3": [], "F4": []}
    for t in raw_tasks:
        low = t["name"].lower()
        if any(k in low for k in ("casco", "estructur", "concreto", "ciment", "zapat", "column", "viga", "losa", "acero")):
            spans["F1"].append((t["start"], t["finish"]))
        if any(k in low for k in ("albañil", "albanil", "muro", "tarrajeo", "vano", "tabiqu")):
            spans["F2"].append((t["start"], t["finish"]))
        if any(k in low for k in ("instalac", "sanitar", "eléctric", "electric", "empotr", "agua", "desag")):
            spans["F3"].append((t["start"], t["finish"]))
        if any(k in low for k in ("acabad", "pintur", "piso", "cerámic", "ceramic", "puerta", "ventana", "equipamiento")):
            spans["F4"].append((t["start"], t["finish"]))

    defaults = default_schedule()
    out: list[PhaseScheduleItem] = []
    for base in defaults:
        pts = spans.get(base.phase_id) or []
        if pts:
            min_s = min(p[0] for p in pts)
            max_f = max(p[1] for p in pts)
            start_w = max(1, (min_s - proj_start).days // 7 + 1)
            dur_w = max(1, math.ceil(max(1, (max_f - min_s).days) / 7))
            out.append(PhaseScheduleItem(
                phase_id=base.phase_id, name=base.name, start_week=start_w, duration_weeks=dur_w, color=base.color
            ))
        else:
            out.append(base)
    return out


def _parse_schedule_upload(data: bytes, filename: str | None, version: str | None = None) -> list[PhaseScheduleItem]:
    fname = (filename or "").lower()
    if fname.endswith(".xml") or data.lstrip().startswith((b"<?xml", b"<Project")):
        return _parse_msproject_xml(data, version=version)
    rows: list[list] = []
    if fname.endswith(".csv"):
        text = data.decode("utf-8-sig", errors="replace")
        rows = list(csv.reader(io.StringIO(text)))
    else:
        wb = load_workbook(io.BytesIO(data), read_only=True, data_only=True)
        ws = wb.worksheets[0]
        rows = [list(r) for r in ws.iter_rows(values_only=True)]
        wb.close()
    defaults = {d.phase_id: d for d in default_schedule()}
    parsed: list[PhaseScheduleItem] = []
    for raw in rows[1:]:
        if not raw or not raw[0]:
            continue
        pid = str(raw[0]).strip().upper()
        if pid not in ("F1", "F2", "F3", "F4"):
            continue
        base = defaults[pid]
        name = str(raw[1]).strip() if len(raw) > 1 and raw[1] else base.name
        try:
            start = max(1, int(float(raw[2]))) if len(raw) > 2 and raw[2] is not None else base.start_week
            dur = max(1, int(float(raw[3]))) if len(raw) > 3 and raw[3] is not None else base.duration_weeks
        except (ValueError, TypeError) as exc:
            raise HTTPException(422, f"valores numéricos no válidos en fila de {pid}") from exc
        parsed.append(PhaseScheduleItem(phase_id=pid, name=name, start_week=start, duration_weeks=dur, color=base.color))
    if not parsed:
        raise HTTPException(422, "no se encontraron filas válidas (usa códigos F1, F2, F3, F4 en la primera columna)")
    return parsed


# --------------------------------------------------------------------------- #
# Construcción del servicio
# --------------------------------------------------------------------------- #


def build_service(settings: Settings, team_repo: FileTeamRepository) -> KipuService:
    """Raíz de composición: crea los adaptadores y los inyecta en el caso de uso."""
    catalog_path = team_repo.catalog_path() or settings.catalog_path
    return KipuService(
        load_catalog(catalog_path),
        budget_reader=ExcelBudgetReader(),
        store=FileProjectRepository(settings.data_dir),
        team=team_repo.team(),
    )


def build_narrator(settings: Settings) -> Narrator:
    if not settings.ai_enabled:
        return Narrator(None)  # objeto nulo: el sistema funciona igual, con plantillas
    return Narrator(GeminiClient(
        settings.gemini_api_key, settings.gemini_model, base_url=settings.gemini_base_url,
        timeout_s=settings.gemini_timeout_s, cache_dir=Path(settings.data_dir) / "ai_cache"))


async def _read(file: UploadFile) -> bytes:
    data = await file.read(MAX_UPLOAD_BYTES + 1)
    if len(data) > MAX_UPLOAD_BYTES:
        raise HTTPException(413, "archivo demasiado grande (máximo 25 MB)")
    return data


# --------------------------------------------------------------------------- #
# App
# --------------------------------------------------------------------------- #


def create_app(service: KipuService, narrator: Narrator, settings: Settings,
               team_repo: FileTeamRepository) -> FastAPI:
    app = FastAPI(title="KipuBIM 5D", version="1.0.0",
                  description="Auditoría presupuestal BIM 5D con motor determinista.")
    app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"],
                       allow_headers=["*"])
    app.state.service, app.state.narrator, app.state.hub = service, narrator, Hub()
    hub: Hub = app.state.hub
    norma_rag = NormaRag(cache_dir=Path(settings.data_dir))
    app.state.norma_rag = norma_rag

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
        catalog = None
        if team.catalog:
            path = team_repo.save(data, team.catalog, team)
            catalog = build_catalog(team.catalog, str(path))
        loaded = service.apply_team_data(team, catalog, data, project_id)
        if project_id:
            await hub.broadcast(project_id, {"action": "project_updated"}, only={"web"})
        return {"report": report.como_dict(), "loaded": loaded}

    @app.get(f"{api}/team-data")
    def team_data() -> dict:
        t = service.team
        if t is None:
            return {"loaded": False}
        return {"loaded": True, **t.model_dump(mode="json", exclude={"catalog"})}

    @app.get(f"{api}/team-data/file")
    def download_team_data():
        path = team_repo.workbook_path()
        if path is None:
            raise NotFound("no hay un libro del equipo cargado para descargar")
        name = (service.team.source_file if service.team and service.team.source_file else "libro_equipo.xlsx")
        return FileResponse(
            path,
            media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            filename=name,
        )

    @app.get(f"{api}/classifier/evaluation")
    def classifier_evaluation() -> dict:
        team = service.team
        if team and team.labeled_descriptions:
            examples = [LabeledExample(d.description, d.unit, d.code)
                        for d in team.labeled_descriptions]
            result = evaluate_classifier(service.catalog, examples)
            return {"dataset": "equipo", **result}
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
    async def sync(payload: SyncPayload, merge: bool = False) -> dict:
        budget = service.sync(payload, merge=merge)
        if budget is None:
            await hub.broadcast(payload.project_id, {"action": "project_updated"}, only={"web"})
            return {"project_id": payload.project_id, "stored_as": "cad_2d",
                    "elements": len(payload.elements)}
        stored = service.payload(payload.project_id, payload.version)
        audit = service.audit(payload.project_id, payload.version)
        await hub.broadcast(payload.project_id, {"action": "project_updated",
                                                 "version": payload.version}, only={"web"})
        return {
            "project_id": payload.project_id,
            "version": payload.version,
            "stored_as": "bim_3d",
            "merged": merge,
            "elements": len(stored.elements),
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

    @app.post(f"{api}/projects/{{project_id}}/preliminary/ai-assist",
              response_model=list[SecondOpinion])
    async def ai_assist_preliminary(project_id: str):
        pending = [
            ln for ln in service.preliminary(project_id)
            if ln.classification.status in ("review", "no_match")
        ][:25]
        return await asyncio.to_thread(
            lambda: [narrator.second_opinion(ln, service.catalog) for ln in pending]
        )

    @app.post(f"{api}/projects/{{project_id}}/chat", response_model=ChatAnswer)
    async def chat_project(project_id: str, body: ChatBody):
        summary = service.summary(project_id)
        inputs = service.inputs_overview(project_id)
        context: dict = {
            "proyecto_id": summary.project_id,
            "nombre": summary.name,
            "versiones": summary.versions,
            "catalogo_apus": len(service.catalog.apus),
            "cad": {
                "cargado": inputs["cad"]["loaded"],
                "elementos": inputs["cad"]["total_elements"],
                "niveles": inputs["cad"]["levels"],
            },
            "preliminar": {
                "cargado": inputs["preliminary"]["loaded"],
                "filas": inputs["preliminary"]["rows"],
                "aceptadas": inputs["preliminary"]["accepted"],
                "confirmadas": inputs["preliminary"]["confirmed"],
                "pendientes": inputs["preliminary"]["review"] + inputs["preliminary"]["no_match"],
            },
            "control": {
                "cargado": inputs["control"]["loaded"],
                "filas": inputs["control"]["rows"],
            },
        }
        if summary.versions:
            v = body.version or summary.versions[-1]
            audit = service.audit(project_id, v)
            budget = service.budget(project_id, v)
            context["auditoria"] = audit_facts(audit, top=10)
            by_code: dict[str, dict] = {}
            for ln in budget.lines:
                entry = by_code.setdefault(
                    ln.code,
                    {"codigo": ln.code, "partida": ln.name, "unidad": ln.unit,
                     "parcial_num": 0.0, "origen": set(), "norma": ln.norm_reference},
                )
                entry["parcial_num"] += float(ln.subtotal_pen)
                entry["origen"].add(ln.origin)
            top_partidas = sorted(by_code.values(), key=lambda x: -x["parcial_num"])[:8]
            context["top_partidas"] = [
                {"codigo": p["codigo"], "partida": p["partida"],
                 "parcial": f"S/ {p['parcial_num']:,.2f}",
                 "origen": sorted(p["origen"]), "norma": p["norma"]}
                for p in top_partidas
            ]
            if len(summary.versions) >= 2:
                try:
                    context["cambios"] = diff_facts(service.diff(project_id, None, v), top=6)
                except NotFound:
                    pass
        citations = [c.model_dump() for c in norma_rag.search(body.question, top_k=3)] if norma_rag.available else []
        return await asyncio.to_thread(narrator.ask_project, body.question, context, citations)

    @app.get(f"{api}/projects/{{project_id}}/preliminary/audit")
    def preliminary_audit(project_id: str):
        return service.preliminary_audit(project_id)

    @app.post(f"{api}/projects/{{project_id}}/control")
    async def upload_control(project_id: str, file: UploadFile = File(...)):
        lines = service.load_control(project_id, await _read(file))
        await hub.broadcast(project_id, {"action": "project_updated"}, only={"web"})
        return lines

    @app.get(f"{api}/projects/{{project_id}}/control")
    def get_control(project_id: str):
        return service.control(project_id)

    @app.get(f"{api}/projects/{{project_id}}/inputs")
    def project_inputs(project_id: str) -> dict:
        info = service.inputs_overview(project_id)
        info["team"]["has_file"] = team_repo.workbook_path() is not None
        return info

    @app.get(f"{api}/projects/{{project_id}}/files/preliminary")
    def download_preliminary(project_id: str):
        data = service.excel_bytes(project_id, "preliminary")
        return Response(
            content=data,
            media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            headers={"Content-Disposition": f'attachment; filename="{project_id}_preliminar.xlsx"'},
        )

    @app.get(f"{api}/projects/{{project_id}}/files/control")
    def download_control(project_id: str):
        data = service.excel_bytes(project_id, "control")
        return Response(
            content=data,
            media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            headers={"Content-Disposition": f'attachment; filename="{project_id}_control.xlsx"'},
        )

    @app.get(f"{api}/projects/{{project_id}}/files/model")
    def download_model(project_id: str, version: str | None = None):
        payload = service.payload(project_id, version)
        return Response(
            content=payload.model_dump_json(indent=2),
            media_type="application/json",
            headers={"Content-Disposition": f'attachment; filename="{project_id}_{payload.version}.json"'},
        )

    @app.get(f"{api}/projects/{{project_id}}/files/cad")
    def download_cad(project_id: str):
        payload = service.cad(project_id)
        return Response(
            content=payload.model_dump_json(indent=2),
            media_type="application/json",
            headers={"Content-Disposition": f'attachment; filename="{project_id}_cad_2d.json"'},
        )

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

    # -- fases, cronograma Gantt, riesgos Monte Carlo, BCRP y RAG normativo -- #

    @app.get(f"{api}/projects/{{project_id}}/phases")
    def get_phases(
        project_id: str,
        version: str | None = None,
        gg_pct: float = Query(10.0, ge=0, le=50),
        utility_pct: float = Query(8.0, ge=0, le=50),
        igv_pct: float = Query(18.0, ge=0, le=30),
    ):
        return service.phases(project_id, version, gg_pct=gg_pct, utility_pct=utility_pct, igv_pct=igv_pct)

    @app.put(f"{api}/projects/{{project_id}}/phases")
    async def put_phases(
        project_id: str,
        body: ScheduleBody,
        version: str | None = None,
        gg_pct: float = Query(10.0, ge=0, le=50),
        utility_pct: float = Query(8.0, ge=0, le=50),
        igv_pct: float = Query(18.0, ge=0, le=30),
    ):
        report = service.save_schedule(
            project_id, body.schedule, version, gg_pct=gg_pct, utility_pct=utility_pct, igv_pct=igv_pct
        )
        await hub.broadcast(project_id, {"action": "project_updated"}, only={"web"})
        return report

    @app.post(f"{api}/projects/{{project_id}}/phases/upload")
    async def upload_phases(
        project_id: str,
        file: UploadFile = File(...),
        version: str | None = None,
    ):
        items = _parse_schedule_upload(await _read(file), file.filename, version=version)
        report = service.save_schedule(project_id, items, version)
        await hub.broadcast(project_id, {"action": "project_updated"}, only={"web"})
        return report

    @app.get(f"{api}/projects/{{project_id}}/phases/template")
    def phases_template(project_id: str):
        wb = Workbook()
        ws = wb.active
        ws.title = "Cronograma"
        ws.append(["Fase", "Nombre", "Semana inicio", "Duración (semanas)"])
        for item in default_schedule():
            ws.append([item.phase_id, item.name, item.start_week, item.duration_weeks])
        buf = io.BytesIO()
        wb.save(buf)
        return Response(
            content=buf.getvalue(),
            media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            headers={"Content-Disposition": f'attachment; filename="{project_id}_cronograma.xlsx"'},
        )

    @app.get(f"{api}/market")
    async def market_snapshot():
        return await asyncio.to_thread(get_market_snapshot)

    @app.get(f"{api}/projects/{{project_id}}/risk")
    async def project_risk(
        project_id: str,
        version: str | None = None,
        region: str = "arequipa",
        iterations: int = Query(1000, ge=200, le=5000),
        gg_pct: float = Query(10.0, ge=0, le=50),
        utility_pct: float = Query(8.0, ge=0, le=50),
        igv_pct: float = Query(18.0, ge=0, le=30),
    ):
        mkt = await asyncio.to_thread(get_market_snapshot)
        report = service.risk(
            project_id,
            version=version,
            region=region,
            usd_pen_rate=mkt.usd_pen_rate,
            usd_source=mkt.source,
            iterations=iterations,
            gg_pct=gg_pct,
            utility_pct=utility_pct,
            igv_pct=igv_pct,
        )
        top_drivers = [
            {"insumo": d.driver, "impacto_alto": f"S/ {d.high_impact_pen:,.2f}", "participacion_riesgo": f"{d.variance_share_pct:.1f} %"}
            for d in report.drivers[:3]
        ]
        rfacts = {
            "proyecto": project_id,
            "region": report.region_label,
            "tipo_cambio_usd_pen": f"{report.usd_pen_rate:.3f}",
            "base_total": f"S/ {report.base_total_pen:,.2f}",
            "p50": f"S/ {report.p50_total_pen:,.2f}",
            "p80": f"S/ {report.p80_total_pen:,.2f}",
            "p95": f"S/ {report.p95_total_pen:,.2f}",
            "contingencia_p80": f"S/ {report.recommended_contingency_pen:,.2f}",
            "contingencia_pct": f"{report.recommended_contingency_pct:.1f} %",
            "principales_drivers": top_drivers,
        }
        fallback = (
            f"Con 1,000 simulaciones Monte Carlo en {report.region_label} (USD/PEN {report.usd_pen_rate:.3f}), "
            f"el presupuesto base es S/ {report.base_total_pen:,.2f}, con P80 de S/ {report.p80_total_pen:,.2f} "
            f"(contingencia recomendada S/ {report.recommended_contingency_pen:,.2f} / +{report.recommended_contingency_pct:.1f} %) "
            f"y P95 de S/ {report.p95_total_pen:,.2f}. "
            + (
                f"El mayor riesgo se concentra en {report.drivers[0].driver} ({report.drivers[0].variance_share_pct:.0f} % de la varianza); "
                "se recomienda congelar compras por fase y validar el sustento con el ingeniero."
                if report.drivers
                else "Validar supuestos con el ingeniero."
            )
        )
        brief = await asyncio.to_thread(narrator.risk_report, rfacts, fallback)
        return {**report.model_dump(mode="json"), "ai_brief": brief.model_dump(mode="json")}

    @app.get(f"{api}/norma/status")
    def norma_status():
        return {
            "available": norma_rag.available,
            "total_chunks": norma_rag.total_chunks,
            "total_pages": norma_rag.total_pages,
            "source": "Norma Técnica de Metrados (R.D. N.° 073-2010/VIVIENDA/VMCS-DNC)",
        }

    @app.get(f"{api}/norma/search")
    def norma_search(q: str = Query(..., min_length=2, max_length=200), top_k: int = Query(5, ge=1, le=12)):
        return [c.model_dump(mode="json") for c in norma_rag.search(q, top_k=top_k)]

    # -- exportación de Expediente Técnico (Excel .xlsx y Typst .pdf / .typ) - #

    def _expediente_inputs(project_id: str, version: str | None, region: str, gg_pct: float, utility_pct: float, igv_pct: float):
        summary = service.summary(project_id)
        budget = service.budget(project_id, version)
        audit = service.audit(project_id, budget.version)
        phases = service.phases(project_id, budget.version, gg_pct=gg_pct, utility_pct=utility_pct, igv_pct=igv_pct)
        mkt = get_market_snapshot()
        risk = service.risk(
            project_id,
            version=budget.version,
            region=region,
            usd_pen_rate=mkt.usd_pen_rate,
            usd_source=mkt.source,
            gg_pct=gg_pct,
            utility_pct=utility_pct,
            igv_pct=igv_pct,
        )
        chunks = norma_rag.search("concreto columnas vigas losas encofrado muro ladrillo tarrajeo", top_k=4) if norma_rag.available else []
        return summary, budget, phases, audit, risk, chunks

    @app.get(f"{api}/projects/{{project_id}}/expediente.xlsx")
    async def export_expediente_xlsx(
        project_id: str,
        version: str | None = None,
        region: str = "arequipa",
        gg_pct: float = Query(10.0, ge=0, le=50),
        utility_pct: float = Query(8.0, ge=0, le=50),
        igv_pct: float = Query(18.0, ge=0, le=30),
    ):
        summary, budget, phases, audit, risk, _ = await asyncio.to_thread(
            _expediente_inputs, project_id, version, region, gg_pct, utility_pct, igv_pct
        )
        data = await asyncio.to_thread(
            build_expediente_xlsx, summary.name, project_id, budget, phases, audit, risk
        )
        return Response(
            content=data,
            media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            headers={"Content-Disposition": f'attachment; filename="{project_id}_expediente_{budget.version}.xlsx"'},
        )

    @app.get(f"{api}/projects/{{project_id}}/expediente.pdf")
    async def export_expediente_pdf(
        project_id: str,
        version: str | None = None,
        region: str = "arequipa",
        gg_pct: float = Query(10.0, ge=0, le=50),
        utility_pct: float = Query(8.0, ge=0, le=50),
        igv_pct: float = Query(18.0, ge=0, le=30),
    ):
        summary, budget, phases, audit, risk, chunks = await asyncio.to_thread(
            _expediente_inputs, project_id, version, region, gg_pct, utility_pct, igv_pct
        )
        pdf_bytes, _ = await asyncio.to_thread(
            build_expediente_pdf, summary.name, project_id, budget, phases, audit, risk, chunks
        )
        return Response(
            content=pdf_bytes,
            media_type="application/pdf",
            headers={"Content-Disposition": f'attachment; filename="{project_id}_expediente_{budget.version}.pdf"'},
        )

    @app.get(f"{api}/projects/{{project_id}}/expediente.typ")
    async def export_expediente_typ(
        project_id: str,
        version: str | None = None,
        region: str = "arequipa",
        gg_pct: float = Query(10.0, ge=0, le=50),
        utility_pct: float = Query(8.0, ge=0, le=50),
        igv_pct: float = Query(18.0, ge=0, le=30),
    ):
        summary, budget, phases, audit, risk, chunks = await asyncio.to_thread(
            _expediente_inputs, project_id, version, region, gg_pct, utility_pct, igv_pct
        )
        typ_src = await asyncio.to_thread(
            build_expediente_typst, summary.name, project_id, budget, phases, audit, risk, chunks
        )
        return Response(
            content=typ_src.encode("utf-8"),
            media_type="text/plain; charset=utf-8",
            headers={"Content-Disposition": f'attachment; filename="{project_id}_expediente_{budget.version}.typ"'},
        )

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
_team_repo = FileTeamRepository(_settings.data_dir)
service = build_service(_settings, _team_repo)
app = create_app(service, build_narrator(_settings), _settings, _team_repo)
