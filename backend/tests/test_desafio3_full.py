import json
from pathlib import Path

from fastapi.testclient import TestClient

from kipubim.interfaces.api import app

ROOT = Path(__file__).resolve().parents[2]
D3 = ROOT / "datos" / "desafio3"
client = TestClient(app)


def test_desafio3_end_to_end_audit_phases_risk_rag_and_expediente():
    pid = "test-d3-full-01"
    assert client.post("/api/v1/projects", json={"project_id": pid, "name": "Multifamiliar UNSA D3"}).status_code == 201

    # 1) Subir libro oficial del Desafío 3 (códigos EST/ARQ/SAN/ELE + 34 APUs + control)
    with (D3 / "kipubim_datos_desafio3.xlsx").open("rb") as fh:
        r_team = client.post(f"/api/v1/team-data?project_id={pid}", files={"file": fh})
    assert r_team.status_code == 200, r_team.text
    assert r_team.json()["loaded"]["apus"] == 34

    # 2) Subir 07_Presupuesto_con_Errores.xlsx y auditar: debe detectar los 5/5 tipos de error
    with (D3 / "presupuesto_errores_desafio3.xlsx").open("rb") as fh:
        assert client.post(f"/api/v1/projects/{pid}/preliminary", files={"file": fh}).status_code == 200
    r_pa = client.get(f"/api/v1/projects/{pid}/preliminary/audit")
    assert r_pa.status_code == 200
    alert_types = {a["type"] for a in r_pa.json()}
    assert {
        "duplicate_charge",
        "classification_review",
        "unit_mismatch",
        "price_mismatch",
        "arithmetic_error",
    }.issubset(alert_types), f"Faltaron alertas: {alert_types}"

    # 3) Sincronizar V01 y V02 oficiales
    for ver_file in ("v1_desafio3.json", "v2_desafio3.json"):
        payload = json.loads((D3 / ver_file).read_text(encoding="utf-8"))
        payload["project_id"] = pid
        assert client.post("/api/v1/sync", json=payload).status_code == 200

    # 4) Fases + Cronograma Gantt + Flujo de Caja + carga Excel
    r_ph = client.get(f"/api/v1/projects/{pid}/phases?version=v1")
    assert r_ph.status_code == 200
    ph = r_ph.json()
    assert len(ph["phases"]) == 4
    assert ph["cashflow"][-1]["cumulative_pct"] == 100.0

    with (D3 / "cronograma_desafio3.xlsx").open("rb") as fh:
        r_up = client.post(f"/api/v1/projects/{pid}/phases/upload?version=v1", files={"file": fh})
    assert r_up.status_code == 200

    assert client.get(f"/api/v1/projects/{pid}/phases/template").status_code == 200

    # 5) Riesgos Monte Carlo + Mercado BCRP
    assert client.get("/api/v1/market").status_code == 200
    r_risk = client.get(f"/api/v1/projects/{pid}/risk?version=v1&region=arequipa")
    assert r_risk.status_code == 200
    risk = r_risk.json()
    assert float(risk["p95_total_pen"]) >= float(risk["p80_total_pen"]) >= float(risk["p50_total_pen"])
    assert risk["ai_brief"] is not None

    # 6) RAG Normativo sobre PDF oficial R.D. 073-2010
    r_ns = client.get("/api/v1/norma/status")
    assert r_ns.status_code == 200
    if r_ns.json()["available"]:
        r_q = client.get("/api/v1/norma/search?q=encofrado%20columnas%20concreto")
        assert r_q.status_code == 200
        assert len(r_q.json()) >= 1
        r_chat = client.post(
            f"/api/v1/projects/{pid}/chat",
            json={"question": "¿Cómo se mide el encofrado de columnas según la norma?"},
        )
        assert r_chat.status_code == 200
        assert len(r_chat.json()["norm_citations"]) >= 1

    # 7) Exportación de Expediente Técnico en Excel (.xlsx) y Typst (.pdf / .typ)
    r_xlsx = client.get(f"/api/v1/projects/{pid}/expediente.xlsx?version=v1")
    assert r_xlsx.status_code == 200
    assert r_xlsx.content[:2] == b"PK"

    r_pdf = client.get(f"/api/v1/projects/{pid}/expediente.pdf?version=v1")
    assert r_pdf.status_code == 200
    assert r_pdf.content[:5] == b"%PDF-"

    r_typ = client.get(f"/api/v1/projects/{pid}/expediente.typ?version=v1")
    assert r_typ.status_code == 200
    assert "KipuBIM" in r_typ.text

    # 8. Modo federado (merge=True) y carga de cronograma MS Project XML
    v1_payload = json.loads((D3 / "v1_desafio3.json").read_text(encoding="utf-8"))
    base_count = len(v1_payload["elements"])
    extra_payload = {
        "project_id": pid,
        "version": v1_payload["version"],
        "source": "revit_estructuras",
        "elements": [
            {
                "element_id": v1_payload["elements"][0]["element_id"],
                "global_id": "est-fed-col-001",
                "source_type": "bim_3d",
                "category": "Structural Columns",
                "family_name": "Columna Concreto Armado",
                "type_name": "C-01 30x30",
                "level": "Nivel 1",
                "material": "Concreto f'c=210 kg/cm2",
                "geometry": {"volume_m3": 0.27, "lateral_area_m2": 3.6, "height_m": 3.0},
                "hosted_elements": [],
                "parameters": {"rebar_modeled": True, "rebar_weight_kg": 42.5},
            }
        ],
    }
    r_merge = client.post("/api/v1/sync?merge=true", json=extra_payload)
    assert r_merge.status_code == 200, r_merge.text
    assert r_merge.json()["merged"] is True
    assert r_merge.json()["elements"] == base_count + 1

    xml_path = ROOT / "demo" / "KipuBIM_5D_Cronograma_Completo.xml"
    if xml_path.exists():
        r_xml = client.post(
            f"/api/v1/projects/{pid}/phases/upload",
            files={"file": (xml_path.name, xml_path.read_bytes(), "application/xml")},
        )
        assert r_xml.status_code == 200, r_xml.text
        xml_phases = r_xml.json()
        assert xml_phases["total_weeks"] >= 16
        assert len(xml_phases["phases"]) == 4

    assert client.delete(f"/api/v1/projects/{pid}").status_code == 204
