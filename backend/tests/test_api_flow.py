"""Flujo completo de la demo sobre el caso de prueba sintético (samples/)."""

import json
from decimal import Decimal

import pytest
from conftest import SAMPLES
from fastapi.testclient import TestClient

PID = "edificio-arequipa-01"


@pytest.fixture(scope="module")
def client():
    from kipubim.interfaces.api import app, service

    service.projects.clear()
    with TestClient(app) as c:
        yield c


def _post_json(client, name):
    r = client.post("/api/v1/sync", json=json.loads((SAMPLES / name).read_text()))
    assert r.status_code == 200, r.text
    return r.json()


def _upload(client, path, name):
    with open(SAMPLES / name, "rb") as fh:
        r = client.post(f"/api/v1/projects/{PID}/{path}", files={"file": (name, fh)})
    assert r.status_code == 200, r.text
    return r.json()


def test_full_demo_flow(client):
    # 1. Sync v1 + plano 2D + Excel preliminar.
    v1 = _post_json(client, "v1.json")
    assert v1["stored_as"] == "bim_3d" and v1["unassigned"] == 0
    assert _post_json(client, "cad_v1.json")["stored_as"] == "cad_2d"
    lines = _upload(client, "preliminary", "presupuesto_preliminar.xlsx")
    statuses = {l["description_raw"]: l["classification"]["status"] for l in lines}
    assert statuses["Conc. col. f'c 210"] == "accepted"
    assert statuses["Encof y desencof"] == "review"
    assert statuses["Obras provisionales y trabajos preliminares"] == "no_match"

    # 2. Auditoría: las 3 familias de alertas críticas.
    audit = client.get(f"/api/v1/projects/{PID}/audit").json()
    types = {a["type"] for a in audit["alerts"]}
    assert {"duplicate_element", "duplicate_charge", "mismatch_2d3d", "missing_in_3d",
            "ghost_item", "quantity_mismatch", "classification_review"} <= types
    tarrajeo = next(a for a in audit["alerts"] if a["part_code"] == "OE.3.2.1")
    assert tarrajeo["type"] == "ghost_item" and not tarrajeo["requires_engineer_review"]
    assert tarrajeo["ai_evidence"]["method"] == "absence_check"
    # Las ausencias que podrían estar en una línea pendiente se marcan para revisión.
    encof_col = next(a for a in audit["alerts"] if a["part_code"] == "OE.2.3.7.2")
    assert encof_col["requires_engineer_review"]
    # Solo exige presencia en 2D para los niveles que cubre el plano (Nivel 2).
    missing_2d = [a["element_id"] for a in audit["alerts"] if a["type"] == "missing_in_2d"]
    assert missing_2d == ["3108"]
    ids = [a["id"] for a in audit["alerts"]]
    assert ids == [f"ALT-{i:03d}" for i in range(1, len(ids) + 1)]

    # 3. El ingeniero confirma la línea ambigua → deja de ser pendiente.
    row = next(l["row"] for l in lines if l["description_raw"] == "Encof y desencof")
    r = client.post(f"/api/v1/projects/{PID}/preliminary/{row}/confirm", json={"code": "OE.2.3.8.2"})
    assert r.json()["classification"]["status"] == "confirmed"
    audit2 = client.get(f"/api/v1/projects/{PID}/audit").json()
    assert not any(a["part_code"] == "OE.2.3.8.2" and a["type"] == "ghost_item" for a in audit2["alerts"])

    # 4. Budget Diff v1 → v2.
    v2 = _post_json(client, "v2.json")
    assert Decimal(v2["delta_vs_previous_pen"]) > 0
    diff = client.get(f"/api/v1/projects/{PID}/diff").json()
    changed = {c["element_id"]: c for c in diff["element_changes"]}
    assert set(changed) == {"8492", "3201"}
    assert changed["8492"]["geometry_changes"]["length_m"] == [6.2, 8.0]
    assert Decimal(diff["delta_pen"]) == sum(Decimal(c["delta_pen"]) for c in diff["element_changes"])
    assert "8492" in diff["executive_summary"]

    # 5. Contraste contra el presupuesto de control.
    _upload(client, "control", "control_sintetico.xlsx")
    table = client.get(f"/api/v1/projects/{PID}/contrast", params={"version": "v1"}).json()
    assert all(row["within_tolerance"] for row in table["rows"])
    assert table["assumptions"]


def test_highlight_reaches_revit_websocket(client):
    with client.websocket_connect(f"/ws/{PID}") as ws:
        r = client.post(f"/api/v1/projects/{PID}/highlight", json={"element_ids": ["8492"]})
        assert r.json()["delivered_to"] == 1
        event = ws.receive_json()
    assert event == {"action": "highlight_elements", "element_ids": ["8492"],
                     "color_rgb": [220, 38, 38], "zoom_to_fit": True}


def test_unknown_project_is_404(client):
    assert client.get("/api/v1/projects/nope/audit").status_code == 404
