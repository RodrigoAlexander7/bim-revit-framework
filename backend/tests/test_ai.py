"""IA verificada: nunca se publica un texto con cifras que el motor no calculó."""

import json

import httpx
import pytest
from conftest import SAMPLES, load_sample

from kipubim.application.narrative import Narrator, unverified_numbers
from kipubim.application.ports import AIError
from kipubim.application.service import KipuService
from kipubim.infrastructure.excel import ExcelBudgetReader
from kipubim.infrastructure.gemini import GeminiClient

PID = "edificio-arequipa-01"


class FakeGenerator:
    model = "fake-model"

    def __init__(self, answer: str | Exception):
        self.answer = answer
        self.calls: list[tuple[str, str, dict | None]] = []

    def generate(self, system, prompt, schema=None):
        self.calls.append((system, prompt, schema))
        if isinstance(self.answer, Exception):
            raise self.answer
        return self.answer


@pytest.fixture(scope="module")
def service(catalog):
    s = KipuService(catalog, budget_reader=ExcelBudgetReader())
    s.sync(load_sample("v1.json"))
    s.sync(load_sample("v2.json"))
    s.load_preliminary(PID, (SAMPLES / "presupuesto_preliminar.xlsx").read_bytes())
    return s


def test_cifras_formateadas():
    facts = '{"total": "S/ 14,850.00", "pct": "+3.4 %", "largo": [6.2, 8.0]}'
    assert unverified_numbers("Subió S/ 14,850.00 (+3.4 %); 6.20 → 8 m.", facts) == []
    assert unverified_numbers("Subió S/ 15,000.00", facts) == ["15,000.00"]


def test_informe_ia_con_cifras_reales(service):
    d = service.diff(PID)
    text = f"El presupuesto pasó a S/ {d.total_after_pen:,.2f} por el muro #8492."
    r = Narrator(FakeGenerator(text)).diff_report(d)
    assert r.source == "ai" and r.text == text and r.verified


def test_informe_con_cifra_inventada_se_descarta(service):
    d = service.diff(PID)
    r = Narrator(FakeGenerator("El costo subió S/ 123,456.78 en 14 días.")).diff_report(d)
    assert r.source == "template" and r.text == d.executive_summary
    assert "123,456.78" in r.note


def test_sin_ia_o_con_error_usa_plantilla(service):
    a = service.audit(PID)
    assert Narrator(None).audit_report(a).source == "template"
    r = Narrator(FakeGenerator(AIError("timeout"))).audit_report(a)
    assert r.source == "template" and "timeout" in r.note


def test_segunda_opinion_solo_entre_candidatas(service, catalog):
    line = next(ln for ln in service.preliminary(PID) if ln.classification.status == "review")
    cands = [c.code for c in line.classification.evidence.candidates]
    gen = FakeGenerator(json.dumps({"codigo": cands[0], "razon": "coincide la descripción"}))
    op = Narrator(gen).second_opinion(line, catalog)
    assert op.available and op.code == cands[0]
    assert gen.calls[0][2]["properties"]["codigo"]["enum"] == [*cands, "NINGUNA"]

    bad = Narrator(FakeGenerator(json.dumps({"codigo": "OE.9.9.9", "razon": "x"})))
    assert not bad.second_opinion(line, catalog).available


def test_cliente_gemini_con_transporte_simulado(tmp_path):
    seen = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        assert request.headers["x-goog-api-key"] == "clave-secreta"
        assert request.url.path.endswith("/models/gemini-4-hydrogen:generateContent")
        return httpx.Response(200, json={"candidates": [{"content": {"parts": [
            {"text": "hola"}]}}]})

    client = GeminiClient("clave-secreta", "gemini-4-hydrogen", base_url="https://x/v1beta",
                          cache_dir=tmp_path, transport=httpx.MockTransport(handler))
    assert client.generate("sys", "prompt") == "hola"
    assert client.generate("sys", "prompt") == "hola"
    assert len(seen) == 1  # la segunda vez sale de la caché


def test_cliente_gemini_no_filtra_la_clave():
    def handler(request):
        return httpx.Response(403, text="API key clave-secreta inválida")

    client = GeminiClient("clave-secreta", "m", base_url="https://x",
                          transport=httpx.MockTransport(handler))
    with pytest.raises(AIError) as exc:
        client.generate("s", "p")
    assert "clave-secreta" not in str(exc.value)
