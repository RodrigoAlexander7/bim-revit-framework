"""Flujo completo por HTTP con los mocks: proyecto → libro del equipo → Revit → DXF → v2.

Usa una app aislada (carpeta de datos propia) armada con la misma raíz de composición
que producción.
"""

import json

import pytest
from conftest import SAMPLES
from fastapi.testclient import TestClient

from kipubim.application.narrative import Narrator
from kipubim.infrastructure.settings import Settings
from kipubim.infrastructure.store import FileTeamRepository
from kipubim.interfaces.api import build_service, create_app

PID = "edificio-arequipa-01"


@pytest.fixture()
def client(tmp_path):
    settings = Settings(KIPUBIM_DATA_DIR=str(tmp_path / "var"),
                        KIPUBIM_WEB_DIST=str(tmp_path / "sin-web"), GEMINI_API_KEY="")
    team_repo = FileTeamRepository(settings.data_dir)
    app = create_app(build_service(settings, team_repo), Narrator(None), settings, team_repo)
    with TestClient(app) as c:
        c.settings = settings
        yield c


def _sync(client, name):
    r = client.post("/api/v1/sync", json=json.loads((SAMPLES / name).read_text()))
    assert r.status_code == 200, r.text
    return r.json()


def _upload(client, url, name, **form):
    with open(SAMPLES / name, "rb") as fh:
        return client.post(url, files={"file": (name, fh)}, data=form)


def test_proyectos_crud(client):
    r = client.post("/api/v1/projects", json={"project_id": PID, "name": "Edificio"})
    assert r.status_code == 201 and r.json()["versions"] == []
    assert client.post("/api/v1/projects", json={"project_id": PID, "name": "x"}).status_code == 409
    assert client.post("/api/v1/projects", json={"project_id": "Mal Id", "name": "x"}).status_code == 422
    assert [p["project_id"] for p in client.get("/api/v1/projects").json()] == [PID]
    assert client.delete(f"/api/v1/projects/{PID}").status_code == 204
    assert client.get(f"/api/v1/projects/{PID}").status_code == 404


def test_flujo_completo_con_mocks(client):
    client.post("/api/v1/projects", json={"project_id": PID, "name": "Edificio Arequipa"})

    # 1. Libro del equipo (catálogo, escenarios, errores sembrados, presupuestos).
    r = _upload(client, f"/api/v1/team-data?project_id={PID}", "kipubim_datos_ejemplo.xlsx")
    assert r.status_code == 200, r.text
    loaded = r.json()["loaded"]
    assert loaded["apus"] == 23 and loaded["scenarios"] == 3 and loaded["seeded_errors"] == 7
    assert loaded["control_lines"] > 0 and loaded["preliminary_lines"] > 0
    assert client.get("/api/v1/team-data").json()["loaded"]

    # 2. Revit sincroniza v1; la web conectada recibe el aviso en vivo.
    with client.websocket_connect(f"/ws/{PID}?client=web") as web:
        v1 = _sync(client, "v1.json")
        assert web.receive_json()["action"] in ("clients_changed", "project_updated")
    assert v1["stored_as"] == "bim_3d"

    # 3. Plano DXF del Nivel 2 (estricto: cumple las reglas).
    r = _upload(client, f"/api/v1/projects/{PID}/cad", "plano_nivel2.dxf",
                level="Nivel 2", elevation_m="3.0", height_m="2.5")
    assert r.status_code == 200, r.text
    assert r.json()["stored_elements"] == 11

    # 4. Autoevaluación: la auditoría encuentra los 7 errores sembrados.
    exam = client.get(f"/api/v1/projects/{PID}/exam").json()
    missing = [i["seeded"]["id"] for i in exam["items"] if not i["detected"]]
    assert exam["total"] == 7 and missing == []

    # 5. Escenarios del equipo y costo de no usar BIM.
    results = client.get(f"/api/v1/projects/{PID}/scenarios").json()
    assert [x["scenario"]["id"] for x in results] == ["ESC-01", "ESC-02", "ESC-03"]
    assert all(float(x["delta_pen"]) != 0 for x in results)
    nb = client.get(f"/api/v1/projects/{PID}/no-bim", params={"rework_factor": 1.5}).json()
    assert float(nb["savings_pen"]) > 0

    # 6. Contraste contra el control y v2 con Budget Diff + informe (plantilla sin IA).
    table = client.get(f"/api/v1/projects/{PID}/contrast").json()
    assert table["rows"] and table["assumptions"]
    _sync(client, "v2.json")
    report = client.get(f"/api/v1/projects/{PID}/diff/report").json()
    assert report["source"] == "template" and "8492" in report["text"]


def test_dxf_con_errores_no_se_carga_salvo_que_se_fuerce(client):
    client.post("/api/v1/projects", json={"project_id": PID, "name": "E"})
    r = _upload(client, f"/api/v1/projects/{PID}/cad", "plano_con_errores.dxf")
    assert r.status_code == 422 and r.json()["report"]["errors"]
    r = _upload(client, f"/api/v1/projects/{PID}/cad", "plano_con_errores.dxf", strict="false")
    assert r.status_code == 200 and r.json()["stored_elements"] == 1
    check = _upload(client, f"/api/v1/projects/{PID}/cad/check", "plano_con_errores.dxf")
    assert check.json()["ok"] is False


def test_libro_con_errores_devuelve_el_reporte(client):
    from io import BytesIO

    from kipubim.infrastructure.datos import formato as F
    from kipubim.infrastructure.datos.plantilla import escribir_filas, libro_vacio

    wb = libro_vacio()
    escribir_filas(wb, F.APUS, [{"codigo": "OE.1", "nombre": "x", "unidad": "M3"}])
    buf = BytesIO()
    wb.save(buf)
    r = client.post("/api/v1/team-data", files={"file": ("libro.xlsx", buf.getvalue())})
    assert r.status_code == 422
    pestanas = {p["pestana"]: p for p in r.json()["report"]["pestanas"]}
    assert pestanas["APUs"]["responsable"] == "Christian" and pestanas["APUs"]["errores"]


def test_resaltado_solo_llega_a_los_plugins(client):
    _sync(client, "v1.json")
    with client.websocket_connect(f"/ws/{PID}?client=revit") as revit, \
            client.websocket_connect(f"/ws/{PID}?client=web"):
        assert client.get(f"/api/v1/projects/{PID}/clients").json() == {"revit": 1, "web": 1}
        r = client.post(f"/api/v1/projects/{PID}/highlight", json={"element_ids": ["8492"]})
        assert r.json()["delivered_to"] == 1
        assert revit.receive_json()["element_ids"] == ["8492"]


def test_salud_y_estado_ia(client):
    h = client.get("/health").json()
    assert h["status"] == "ok" and h["ai"]["enabled"] is False
    assert client.get("/api/v1/ai/status").json()["configured_model"] == "gemini-4-hydrogen"
