from decimal import Decimal

import pytest

from kipubim.domain.engine import CostEngine
from kipubim.domain.formulas import FormulaError, MissingVariable, evaluate
from kipubim.domain.models import Element, Geometry, SyncPayload


def test_formula_evaluator_is_restricted():
    assert evaluate("volume_m3 * 120", {"volume_m3": 0.48}) == pytest.approx(57.6)
    assert evaluate("max(area_m2, 1) / 2", {"area_m2": 4}) == 2
    with pytest.raises(MissingVariable):
        evaluate("lateral_area_m2", {})
    for bad in ["__import__('os')", "volume_m3 ** 2", "open('x')", "a.b"]:
        with pytest.raises(FormulaError):
            evaluate(bad, {"volume_m3": 1, "a": 1})


def _payload(*elements):
    return SyncPayload(project_id="p", version="v1", elements=list(elements))


def test_column_generates_modeled_and_ghost_lines(catalog, classifier):
    col = Element(
        element_id="1", category="Structural Columns", family_name="C1",
        material="Concreto", geometry=Geometry(volume_m3=0.48, lateral_area_m2=4.8),
    )
    budget = CostEngine(catalog, classifier).build_budget(_payload(col))
    by_code = {line.code: line for line in budget.lines}
    assert by_code["OE.2.3.7.1"].origin == "modeled"
    assert by_code["OE.2.3.7.1"].quantity == Decimal("0.4800")
    # Partidas fantasma: encofrado, acero por cuantía y tarrajeo.
    assert by_code["OE.2.3.7.2"].quantity == Decimal("4.8000")
    assert by_code["OE.2.3.7.3"].quantity == Decimal("57.6000")
    assert by_code["OE.3.2.2"].origin == "ghost"
    # Cálculo exacto y trazable: subtotal = metrado × precio unitario del APU.
    concrete = by_code["OE.2.3.7.1"]
    assert concrete.subtotal_pen == Decimal("233.09")  # 0.48 × 485.60 = 233.088
    assert budget.total_cost_pen == sum(line.subtotal_pen for line in budget.lines)


def test_rebar_ghost_skipped_when_rebar_is_modeled(catalog, classifier):
    col = Element(
        element_id="1", category="Structural Columns", parameters={"rebar_modeled": True},
        geometry=Geometry(volume_m3=0.48, lateral_area_m2=4.8),
    )
    codes = {line.code for line in CostEngine(catalog, classifier).build_budget(_payload(col)).lines}
    assert "OE.2.3.7.3" not in codes


def test_missing_geometry_is_reported_not_invented(catalog, classifier):
    col = Element(element_id="9", category="Structural Columns", geometry=Geometry(volume_m3=0.5))
    budget = CostEngine(catalog, classifier).build_budget(_payload(col))
    assert budget.lines == []
    assert budget.unassigned[0].element_id == "9"
    assert "lateral_area_m2" in budget.unassigned[0].reason


def test_misnamed_generic_family_is_classified_by_ai(catalog, classifier):
    el = Element(
        element_id="5001", category="Generic Models", family_name="Col_C2_30x50",
        material="Concreto f'c=210", geometry=Geometry(volume_m3=0.45, lateral_area_m2=4.8),
    )
    budget = CostEngine(catalog, classifier).build_budget(_payload(el))
    c = budget.element_classifications["5001"]
    assert c.code == "OE.2.3.7.1"
    assert c.status == "accepted"
    assert {line.assignment for line in budget.lines} == {"ai"}


def test_budget_is_deterministic(catalog, classifier):
    from conftest import load_sample

    payload = load_sample("v1.json")
    a = CostEngine(catalog, classifier).build_budget(payload)
    b = CostEngine(catalog, classifier).build_budget(payload)
    assert a.model_dump() == b.model_dump()
