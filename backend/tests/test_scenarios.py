"""Escenarios what-if y costo de no usar BIM: aritmética determinista."""

from decimal import Decimal

import pytest
from conftest import load_sample

from kipubim.domain.engine import CostEngine
from kipubim.domain.models import Alert, AuditResponse, Scenario
from kipubim.domain.scenarios import ScenarioError, evaluate, no_bim_estimate


@pytest.fixture(scope="module")
def budget(catalog, classifier):
    return CostEngine(catalog, classifier).build_budget(load_sample("v1.json"))


def test_alza_de_materiales_en_todas(budget, catalog):
    s = Scenario(id="E1", name="Materiales +10 %", kind="price_change", part_code="TODAS",
                 component="materiales_pen", change_pct=10)
    r = evaluate(budget, catalog, s)
    assert r.total_before_pen == budget.total_cost_pen
    materiales = sum(
        (q * catalog.apus[c].components.materiales_pen
         for c, q in budget.quantity_by_code().items()), Decimal("0"))
    assert float(r.delta_pen) == pytest.approx(float(materiales) * 0.10, abs=0.5)
    assert r.labor_hours_after == r.labor_hours_before  # el precio no cambia el rendimiento
    assert r.assumptions


def test_variacion_de_una_partida(budget, catalog):
    s = Scenario(id="E2", name="Acero columnas", kind="price_change", part_code="OE.2.3.7.3",
                 component="unit_price", change_pct=15)
    r = evaluate(budget, catalog, s)
    assert [ln.code for ln in r.lines] == ["OE.2.3.7.3"]
    ln = r.lines[0]
    assert float(ln.subtotal_after_pen) == pytest.approx(
        float(ln.quantity * ln.unit_price_after_pen), abs=0.05)
    assert r.total_after_pen - r.total_before_pen == ln.subtotal_after_pen - ln.subtotal_before_pen


def test_alternativa_constructiva(budget, catalog):
    s = Scenario(id="E3", name="Alternativa", kind="alternative", part_code="OE.3.1.1",
                 alternative_code="OE.3.2.1")
    r = evaluate(budget, catalog, s)
    (ln,) = r.lines
    assert ln.replaced_by == "OE.3.2.1"
    assert ln.unit_price_after_pen == catalog.apus["OE.3.2.1"].unit_price_pen


def test_alternativa_con_otra_unidad_se_rechaza(budget, catalog):
    s = Scenario(id="E4", name="x", kind="alternative", part_code="OE.3.1.1",
                 alternative_code="OE.2.3.7.1")  # m2 → m3
    with pytest.raises(ScenarioError, match="no se puede reemplazar"):
        evaluate(budget, catalog, s)


def test_costo_de_no_usar_bim():
    audit = AuditResponse(project_id="p", version="v1", total_cost_pen=Decimal("1000"),
                          executive_summary="", alerts=[
                              Alert(id="A", type="ghost_item", severity="high", message="",
                                    estimated_impact_pen=Decimal("100")),
                              Alert(id="B", type="mismatch_2d3d", severity="high", message="",
                                    estimated_impact_pen=Decimal("999"))])
    est = no_bim_estimate(audit, 1.5)
    assert est.detected_impact_pen == Decimal("100.00") and est.alerts_counted == 1
    assert est.cost_in_field_pen == Decimal("150.00") and est.savings_pen == Decimal("50.00")
    assert no_bim_estimate(audit, None).savings_pen is None
    with pytest.raises(ScenarioError):
        no_bim_estimate(audit, 0.5)
