"""Evaluación segura y determinista de fórmulas de metrado.

Las fórmulas del catálogo (ej. ``"volume_m3 * 120"``) se evalúan con un intérprete
restringido sobre el AST: solo números, variables de geometría/parámetros y + - * /.
Nunca se usa ``eval``. Si falta una variable, se lanza ``MissingVariable`` para que el
motor lo reporte en lugar de inventar un valor.
"""

from __future__ import annotations

import ast
import operator
from collections.abc import Callable, Mapping

from .models import Element

_BINOPS: dict[type[ast.operator], Callable[[float, float], float]] = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
}
_UNARY: dict[type[ast.unaryop], Callable[[float], float]] = {
    ast.UAdd: operator.pos,
    ast.USub: operator.neg,
}
_FUNCS: dict[str, Callable[..., float]] = {"min": min, "max": max}


class FormulaError(ValueError):
    pass


class MissingVariable(FormulaError):
    def __init__(self, name: str):
        super().__init__(f"variable '{name}' no disponible en el elemento")
        self.name = name


def element_variables(element: Element) -> dict[str, float]:
    """Variables disponibles para las fórmulas: geometría + parámetros numéricos."""
    values: dict[str, float] = {}
    for key, value in element.geometry.model_dump().items():
        if isinstance(value, (int, float)) and value is not None:
            values[key] = float(value)
    for key, value in element.parameters.items():
        if isinstance(value, bool):
            values[key] = 1.0 if value else 0.0
        elif isinstance(value, (int, float)):
            values[key] = float(value)
    return values


def evaluate(formula: str, variables: Mapping[str, float]) -> float:
    try:
        tree = ast.parse(formula, mode="eval")
    except SyntaxError as exc:
        raise FormulaError(f"fórmula inválida: {formula!r}") from exc
    return _eval(tree.body, variables)


def _eval(node: ast.AST, variables: Mapping[str, float]) -> float:
    if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)):
        return float(node.value)
    if isinstance(node, ast.Name):
        if node.id not in variables:
            raise MissingVariable(node.id)
        return variables[node.id]
    if isinstance(node, ast.BinOp) and type(node.op) in _BINOPS:
        return _BINOPS[type(node.op)](_eval(node.left, variables), _eval(node.right, variables))
    if isinstance(node, ast.UnaryOp) and type(node.op) in _UNARY:
        return _UNARY[type(node.op)](_eval(node.operand, variables))
    if (
        isinstance(node, ast.Call)
        and isinstance(node.func, ast.Name)
        and node.func.id in _FUNCS
        and not node.keywords
    ):
        return _FUNCS[node.func.id](*(_eval(arg, variables) for arg in node.args))
    raise FormulaError(f"expresión no permitida: {ast.dump(node)}")


# --------------------------------------------------------------------------- #
# Condiciones nombradas de las partidas fantasma
# --------------------------------------------------------------------------- #


def _rebar_not_modeled(element: Element) -> bool:
    return element.parameters.get("rebar_modeled") is not True


def _always(element: Element) -> bool:
    return True


CONDITIONS: dict[str, Callable[[Element], bool]] = {
    "if_rebar_not_modeled": _rebar_not_modeled,
    "always": _always,
}


def condition_holds(condition: str | None, element: Element) -> bool:
    if condition is None:
        return True
    try:
        return CONDITIONS[condition](element)
    except KeyError as exc:
        raise FormulaError(f"condición desconocida: {condition!r}") from exc
