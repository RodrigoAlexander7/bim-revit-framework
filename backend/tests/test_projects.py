"""Proyectos como entornos separados y persistencia: reiniciar no pierde nada."""

from decimal import Decimal

import pytest
from conftest import SAMPLES, load_sample

from kipubim.application.service import Conflict, KipuService, NotFound
from kipubim.domain.models import ProjectCreate
from kipubim.infrastructure.excel import ExcelBudgetReader
from kipubim.infrastructure.store import FileProjectRepository, StoreError

PID = "edificio-arequipa-01"


def _service(catalog, root) -> KipuService:
    return KipuService(catalog, budget_reader=ExcelBudgetReader(),
                       store=FileProjectRepository(root))


def test_reiniciar_recupera_todo(catalog, tmp_path):
    s = _service(catalog, tmp_path)
    s.create_project(ProjectCreate(project_id=PID, name="Edificio Arequipa"))
    s.sync(load_sample("v1.json"))
    s.sync(load_sample("v2.json"))
    s.sync(load_sample("cad_v1.json"))
    prelim = s.load_preliminary(PID, (SAMPLES / "presupuesto_preliminar.xlsx").read_bytes())
    row = next(ln.row for ln in prelim if ln.description_raw == "Encof y desencof")
    s.confirm_preliminary(PID, row, "OE.2.3.8.2")
    before = s.audit(PID)

    s2 = _service(catalog, tmp_path)  # "reinicio del servidor"
    summary = s2.summary(PID)
    assert summary.name == "Edificio Arequipa"
    assert summary.versions == ["v1", "v2"]
    assert summary.cad_levels == ["Nivel 2"] and summary.has_preliminary
    assert s2.budget(PID).total_cost_pen == s.budget(PID).total_cost_pen
    confirmed = next(ln for ln in s2.preliminary(PID) if ln.row == row)
    assert confirmed.classification.status == "confirmed"
    assert [a.type for a in s2.audit(PID).alerts] == [a.type for a in before.alerts]


def test_proyectos_separados(catalog, tmp_path):
    s = _service(catalog, tmp_path)
    s.sync(load_sample("v1.json"))
    other = load_sample("v1.json").model_copy(update={"project_id": "otro-edificio"})
    other.elements = other.elements[:5]
    s.sync(other)
    assert s.budget("otro-edificio").total_cost_pen < s.budget(PID).total_cost_pen
    assert {p.project_id for p in s.list_projects()} == {PID, "otro-edificio"}


def test_crear_duplicado_y_borrar(catalog, tmp_path):
    s = _service(catalog, tmp_path)
    s.create_project(ProjectCreate(project_id="casa-1", name="Casa"))
    with pytest.raises(Conflict):
        s.create_project(ProjectCreate(project_id="casa-1", name="Otra"))
    s.delete_project("casa-1")
    with pytest.raises(NotFound):
        s.summary("casa-1")
    assert _service(catalog, tmp_path).list_projects() == []


def test_plano_se_acumula_por_nivel(catalog, tmp_path):
    s = _service(catalog, tmp_path)
    cad = load_sample("cad_v1.json")
    s.add_cad(cad)
    n1 = cad.model_copy(update={"elements": [e.model_copy(update={"level": "Nivel 1"})
                                             for e in cad.elements[:2]]})
    s.add_cad(n1)
    assert len(s.cad(PID).elements) == len(cad.elements) + 2
    s.add_cad(n1)  # volver a subir el Nivel 1 reemplaza solo ese nivel
    assert len(s.cad(PID).elements) == len(cad.elements) + 2


def test_ids_inseguros_se_rechazan(tmp_path):
    repo = FileProjectRepository(tmp_path)
    with pytest.raises(StoreError):
        repo.save_meta("../fuera", {})


def test_total_es_decimal_exacto(catalog, tmp_path):
    s = _service(catalog, tmp_path)
    b = s.sync(load_sample("v1.json"))
    assert isinstance(b.total_cost_pen, Decimal)
    assert b.total_cost_pen == sum((ln.subtotal_pen for ln in b.lines), Decimal("0"))
