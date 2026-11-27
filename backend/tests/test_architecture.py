"""Regla de dependencias de la arquitectura limpia, verificada en cada test.

    interfaces → infrastructure → application → domain

Una capa interna nunca importa de una externa. Si alguien rompe la regla, este test falla
y dice qué archivo y qué import.
"""

import ast
from pathlib import Path

import pytest

PKG = Path(__file__).resolve().parents[1] / "src" / "kipubim"
LAYERS = ["domain", "application", "infrastructure", "interfaces"]
# Qué capas puede importar cada una.
ALLOWED = {
    "domain": {"domain"},
    "application": {"domain", "application"},
    "infrastructure": {"domain", "application", "infrastructure"},
    "interfaces": set(LAYERS),
}
# Librerías de infraestructura que el dominio y la aplicación no pueden usar.
FORBIDDEN_LIBS = {"fastapi", "httpx", "openpyxl", "ezdxf", "uvicorn", "pydantic_settings"}


def _layer_of(module: str, current: str) -> str | None:
    parts = module.split(".")
    if parts[0] == "kipubim" and len(parts) > 1 and parts[1] in LAYERS:
        return parts[1]
    return None


def _imports(path: Path) -> list[tuple[str, int]]:
    rel = path.relative_to(PKG.parent).with_suffix("")
    package = list(rel.parts[:-1])
    out = []
    for node in ast.walk(ast.parse(path.read_text("utf-8"))):
        if isinstance(node, ast.Import):
            out += [(a.name, node.lineno) for a in node.names]
        elif isinstance(node, ast.ImportFrom):
            if node.level:
                base = package[: len(package) - node.level + 1]
                module = ".".join(base + ([node.module] if node.module else []))
            else:
                module = node.module or ""
            out.append((module, node.lineno))
    return out


CASES = [(layer, p) for layer in LAYERS for p in sorted((PKG / layer).rglob("*.py"))]


@pytest.mark.parametrize(("layer", "path"), CASES, ids=lambda v: getattr(v, "name", v))
def test_dependency_rule(layer, path):
    for module, line in _imports(path):
        target = _layer_of(module, layer)
        assert target is None or target in ALLOWED[layer], (
            f"{path.relative_to(PKG)}:{line} ({layer}) no puede importar {module}")
        if layer in ("domain", "application"):
            assert module.split(".")[0] not in FORBIDDEN_LIBS, (
                f"{path.relative_to(PKG)}:{line}: {layer} no puede depender de {module}")
