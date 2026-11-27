"""API FastAPI de KipuBIM 5D.

    uv run uvicorn kipubim.api:app --reload

WebSocket ``/ws/{project_id}``: el plugin de Revit y la Web App se conectan aquí; al
llamar ``POST /api/v1/projects/{id}/highlight`` el backend reenvía el evento
``highlight_elements`` (docs/contrato-datos.md §4) a todos los clientes del proyecto.
"""

from __future__ import annotations

import os
from collections import defaultdict

from fastapi import FastAPI, File, HTTPException, UploadFile, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

from .catalog import DEFAULT_CATALOG, CatalogError, load_catalog
from .excel import ExcelFormatError
from .models import APU, SyncPayload
from .service import KipuService, NotFound

service = KipuService(load_catalog(os.environ.get("KIPUBIM_CATALOG", DEFAULT_CATALOG)))

app = FastAPI(title="KipuBIM 5D", version="0.1.0")
app.add_middleware(
    CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"]
)


def _guard(fn, *args, **kwargs):
    try:
        return fn(*args, **kwargs)
    except NotFound as exc:
        raise HTTPException(404, str(exc).strip("'\"")) from exc
    except (CatalogError, ExcelFormatError) as exc:
        raise HTTPException(422, str(exc)) from exc


@app.get("/health")
def health() -> dict:
    return {"status": "ok", "catalog": service.catalog.source_file, "apus": len(service.catalog.apus)}


@app.get("/api/v1/catalog", response_model=list[APU])
def catalog() -> list[APU]:
    return list(service.catalog.apus.values())


@app.post("/api/v1/sync")
def sync(payload: SyncPayload) -> dict:
    budget = service.sync(payload)
    if budget is None:
        return {"project_id": payload.project_id, "stored_as": "cad_2d", "elements": len(payload.elements)}
    audit = service.audit(payload.project_id, payload.version)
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


@app.post("/api/v1/projects/{project_id}/preliminary")
async def upload_preliminary(project_id: str, file: UploadFile = File(...)):
    data = await file.read()
    return _guard(service.load_preliminary, project_id, data)


class ConfirmBody(BaseModel):
    code: str


@app.post("/api/v1/projects/{project_id}/preliminary/{row}/confirm")
def confirm_preliminary(project_id: str, row: int, body: ConfirmBody):
    return _guard(service.confirm_preliminary, project_id, row, body.code)


@app.post("/api/v1/projects/{project_id}/control")
async def upload_control(project_id: str, file: UploadFile = File(...)):
    data = await file.read()
    return _guard(service.load_control, project_id, data)


@app.get("/api/v1/projects/{project_id}/budget")
def budget(project_id: str, version: str | None = None):
    return _guard(service.budget, project_id, version)


@app.get("/api/v1/projects/{project_id}/audit")
def audit(project_id: str, version: str | None = None):
    return _guard(service.audit, project_id, version)


@app.get("/api/v1/projects/{project_id}/diff")
def diff(project_id: str, from_version: str | None = None, to_version: str | None = None):
    return _guard(service.diff, project_id, from_version, to_version)


@app.get("/api/v1/projects/{project_id}/contrast")
def contrast(project_id: str, version: str | None = None, tolerance_pct: float = 2.0):
    return _guard(service.contrast, project_id, version, tolerance_pct)


# --------------------------------------------------------------------------- #
# Resaltado inverso (Web App → Revit)
# --------------------------------------------------------------------------- #

_clients: dict[str, set[WebSocket]] = defaultdict(set)


class HighlightBody(BaseModel):
    element_ids: list[str]
    color_rgb: tuple[int, int, int] = (220, 38, 38)
    zoom_to_fit: bool = True


class HighlightResult(BaseModel):
    delivered_to: int
    event: dict = Field(default_factory=dict)


@app.post("/api/v1/projects/{project_id}/highlight", response_model=HighlightResult)
async def highlight(project_id: str, body: HighlightBody) -> HighlightResult:
    event = {"action": "highlight_elements", **body.model_dump()}
    delivered = 0
    for ws in list(_clients[project_id]):
        try:
            await ws.send_json(event)
            delivered += 1
        except Exception:  # cliente caído
            _clients[project_id].discard(ws)
    return HighlightResult(delivered_to=delivered, event=event)


@app.websocket("/ws/{project_id}")
async def ws_endpoint(websocket: WebSocket, project_id: str) -> None:
    await websocket.accept()
    _clients[project_id].add(websocket)
    try:
        while True:
            await websocket.receive_text()  # keep-alive; el plugin no necesita enviar nada
    except WebSocketDisconnect:
        pass
    finally:
        _clients[project_id].discard(websocket)
