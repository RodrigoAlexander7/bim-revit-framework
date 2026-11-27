from kipubim.domain.classifier import normalize, normalize_unit
from kipubim.domain.evaluation import evaluate_classifier
from kipubim.infrastructure.labeled_file import DEFAULT_LABELED, load_labeled


def test_normalize_expands_peruvian_abbreviations():
    assert normalize("Conc. col. f'c 210") == "concreto columna fc 210"
    assert normalize("C°A° Zapatas") == "concreto zapata"
    assert normalize("Muro de ladrillo K.K. soga") == "muro ladrillo king kong soga"
    assert normalize("Tarrajeo muros interiores") == "tarrajeo muro interior"
    assert normalize_unit("M³") == "m3"
    assert normalize_unit("Und.") == "und"


def test_clear_description_is_accepted_with_evidence(classifier):
    c = classifier.classify("Conc. col. f'c 210", unit="m3")
    assert c.status == "accepted"
    assert c.code == "OE.2.3.7.1"
    ev = c.evidence
    assert ev.similarity_top1 >= ev.thresholds.tau_sim
    assert ev.margin == round(ev.similarity_top1 - ev.similarity_top2, 4)
    assert len(ev.candidates) == 3


def test_ambiguous_description_goes_to_engineer_review(classifier):
    # "encofrado" sin elemento: columnas, vigas, placas y losas son igual de probables.
    c = classifier.classify("Encof y desencof", unit="m2")
    assert c.status == "review"
    assert c.requires_engineer_review
    assert c.evidence.margin < c.evidence.thresholds.tau_margin


def test_out_of_catalog_description_is_no_match(classifier):
    c = classifier.classify("Obras provisionales y trabajos preliminares", unit="glb")
    assert c.status == "no_match"
    assert c.code is None


def test_unit_mismatch_forces_review(classifier):
    c = classifier.classify("Concreto en columnas f'c=210", unit="m2")
    assert "unit_mismatch" in c.evidence.flags
    assert c.status == "review"


def test_confidence_formula(classifier):
    c = classifier.classify("Encof y desencof")
    ev = c.evidence
    expected = round(ev.similarity_top1 * min(1.0, ev.margin / ev.thresholds.tau_margin), 4)
    assert c.confidence == expected


def test_calibration_report_on_labeled_set(catalog):
    report = evaluate_classifier(catalog, load_labeled(DEFAULT_LABELED))
    current = report["current_thresholds"]
    assert current["n"] >= 40
    assert current["precision"] >= 0.95
    assert current["coverage"] >= 0.80
