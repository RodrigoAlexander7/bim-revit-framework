import json
from pathlib import Path

from fastapi.testclient import TestClient

from kipubim.interfaces.api import app

SAMPLES = Path(__file__).resolve().parents[1] / "samples"
client = TestClient(app)


def test_inputs_overview_downloads_control_and_chat():
    pid = "test-inputs-chat-01"
    r = client.post("/api/v1/projects", json={"project_id": pid, "name": "Proyecto QA"})
    assert r.status_code == 201

    # Estado inicial vacío
    inp0 = client.get(f"/api/v1/projects/{pid}/inputs").json()
    assert inp0["versions"] == []
    assert inp0["cad"]["loaded"] is False
    assert inp0["preliminary"]["loaded"] is False
    assert inp0["control"]["loaded"] is False

    # Chat sin modelo 3D responde con faltantes
    chat0 = client.post(f"/api/v1/projects/{pid}/chat", json={"question": "¿Qué falta cargar?"})
    assert chat0.status_code == 200
    body0 = chat0.json()
    assert body0["source"] == "deterministic"
    assert "Modelo 3D" in body0["answer"]

    # Subir preliminar y control
    with (SAMPLES / "presupuesto_preliminar.xlsx").open("rb") as fh:
        assert client.post(f"/api/v1/projects/{pid}/preliminary", files={"file": fh}).status_code == 200
    with (SAMPLES / "control_sintetico.xlsx").open("rb") as fh:
        assert client.post(f"/api/v1/projects/{pid}/control", files={"file": fh}).status_code == 200

    # Endpoint GET /control y descargas de Excel
    ctrl = client.get(f"/api/v1/projects/{pid}/control")
    assert ctrl.status_code == 200
    assert len(ctrl.json()) > 0

    dl_pre = client.get(f"/api/v1/projects/{pid}/files/preliminary")
    assert dl_pre.status_code == 200
    assert dl_pre.headers["content-type"].startswith("application/vnd.openxmlformats")

    dl_ctrl = client.get(f"/api/v1/projects/{pid}/files/control")
    assert dl_ctrl.status_code == 200

    # AI assist batch (sin API key devuelve available=False pero 200 OK)
    assist = client.post(f"/api/v1/projects/{pid}/preliminary/ai-assist")
    assert assist.status_code == 200
    assert isinstance(assist.json(), list)

    # Subir v1.json y verificar /inputs y descarga de JSON
    payload = json.loads((SAMPLES / "v1.json").read_text(encoding="utf-8"))
    payload["project_id"] = pid
    assert client.post("/api/v1/sync", json=payload).status_code == 200

    inp1 = client.get(f"/api/v1/projects/{pid}/inputs").json()
    assert len(inp1["versions"]) == 1
    assert inp1["preliminary"]["loaded"] is True
    assert inp1["preliminary"]["has_file"] is True
    assert inp1["control"]["loaded"] is True
    assert inp1["control"]["has_file"] is True

    dl_model = client.get(f"/api/v1/projects/{pid}/files/model")
    assert dl_model.status_code == 200
    assert dl_model.headers["content-type"].startswith("application/json")

    chat1 = client.post(f"/api/v1/projects/{pid}/chat", json={"question": "Resume el presupuesto"})
    assert chat1.status_code == 200
    assert "S/" in chat1.json()["answer"]

    assert client.delete(f"/api/v1/projects/{pid}").status_code == 204
