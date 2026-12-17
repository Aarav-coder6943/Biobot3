"""Arithmetic runs in Python. The model is not trusted with the sum.

A language model writes a fluent, well-structured derivation and then gets the
multiplication wrong, and nothing in the answer looks any different when it does. In a
tutor that is worse than useless: the student copies the number.

So where a question is a calculation, the expression is evaluated here and the result is
handed to the model as a fact. The prompt may explain the working. It may not be the
source of the number.

The evaluator walks the expression's syntax tree and refuses anything that is not
arithmetic -- no names, no calls, no attributes, no subscripts, so there is nothing for
a crafted input to reach. Significant figures are applied as the question asks.
"""
from __future__ import annotations

import ast
import math
import operator
import re
from dataclasses import dataclass

_BINARY = {ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul,
           ast.Div: operator.truediv, ast.Pow: operator.pow, ast.Mod: operator.mod,
           ast.FloorDiv: operator.floordiv}
_UNARY = {ast.UAdd: operator.pos, ast.USub: operator.neg}
# The few constants an AS paper uses without defining them.
CONSTANTS = {"pi": math.pi, "e": math.e, "g": 9.81}

# Unicode an exam paper writes arithmetic with.
_SUPERSCRIPT = str.maketrans("⁰¹²³⁴⁵⁶⁷⁸⁹",
                             "0123456789")
# The ten superscript digits are not one range: 1, 2 and 3 are Latin-1 strays, the rest
# are in the superscript block. Matching only the block loses 10⁻³ entirely.
_SUPERS = "⁰¹²³⁴⁵⁶⁷⁸⁹"
_SIG_FIGS = re.compile(r"(\d+)\s*(?:significant figures?|s\.?f\.?|sig\.? figs?)", re.IGNORECASE)
_DECIMALS = re.compile(r"(\d+)\s*decimal places?", re.IGNORECASE)

class NotArithmetic(ValueError):
    """The expression is not something this evaluator will touch."""

@dataclass
class Result:
    value: float
    expression: str
    significant_figures: int | None = None

    @property
    def text(self) -> str:
        if self.significant_figures:
            return format_sig(self.value, self.significant_figures)
        return f"{self.value:g}"

def normalise(expression: str) -> str:
    """Turn what a paper prints into what Python parses: x into *, superscripts into
    powers, the unicode minus into a hyphen."""
    out = (expression.replace("×", "*").replace("÷", "/")
           .replace("−", "-").replace("–", "-")
           .replace("^", "**").replace(",", ""))
    # 10^-3 written as 10 with a superscript tail: 10⁻³
    out = re.sub(f"⁻([{_SUPERS}]+)", lambda m: "**-" + m[1].translate(_SUPERSCRIPT), out)
    out = re.sub(f"([{_SUPERS}]+)", lambda m: "**" + m[1].translate(_SUPERSCRIPT), out)
    return out.strip()

def _eval(node: ast.AST) -> float:
    if isinstance(node, ast.Expression):
        return _eval(node.body)
    if isinstance(node, ast.Constant):
        if isinstance(node.value, bool) or not isinstance(node.value, (int, float)):
            raise NotArithmetic(f"not a number: {node.value!r}")
        return float(node.value)
    if isinstance(node, ast.BinOp) and type(node.op) in _BINARY:
        left, right = _eval(node.left), _eval(node.right)
        if type(node.op) in (ast.Div, ast.FloorDiv, ast.Mod) and right == 0:
            raise NotArithmetic("division by zero")
        if type(node.op) is ast.Pow and abs(right) > 64:
            raise NotArithmetic("the exponent is too large to be an exam answer")
        return _BINARY[type(node.op)](left, right)
    if isinstance(node, ast.UnaryOp) and type(node.op) in _UNARY:
        return _UNARY[type(node.op)](_eval(node.operand))
    if isinstance(node, ast.Name) and node.id in CONSTANTS:
        return CONSTANTS[node.id]
    raise NotArithmetic(f"{type(node).__name__} is not arithmetic")

def evaluate(expression: str, significant_figures: int | None = None) -> Result:
    """Evaluate one arithmetic expression. Raises NotArithmetic on anything else."""
    source = normalise(expression)
    if not source:
        raise NotArithmetic("empty expression")
    try:
        tree = ast.parse(source, mode="eval")
    except SyntaxError as e:
        raise NotArithmetic(f"cannot be read as arithmetic: {expression!r}") from e
    value = _eval(tree)
    if not math.isfinite(value):
        raise NotArithmetic("the result is not a finite number")
    return Result(value=value, expression=source, significant_figures=significant_figures)

def format_sig(value: float, figures: int) -> str:
    """Round to significant figures the way an examiner expects to see it written."""
    if value == 0:
        return "0"
    if figures < 1:
        figures = 1
    rounded = round(value, -int(math.floor(math.log10(abs(value)))) + (figures - 1))
    exponent = math.floor(math.log10(abs(rounded)))
    if -4 < exponent < figures + 3:
        text = f"{rounded:.{max(0, figures - 1 - exponent)}f}"
        return text.rstrip("0").rstrip(".") if "." in text else text
    return f"{rounded:.{figures - 1}e}"

def requested_figures(question: str) -> int | None:
    """'Give your answer to 3 significant figures' -> 3."""
    if (m := _SIG_FIGS.search(question)):
        return int(m[1])
    if (m := _DECIMALS.search(question)):
        return None                     # decimal places are not significant figures
    return None

def decimal_places(question: str) -> int | None:
    m = _DECIMALS.search(question)
    return int(m[1]) if m else None

def try_evaluate(expression: str, question: str = "") -> Result | None:
    """Best effort, for the tutor: a number when the expression really is arithmetic,
    and None when it is not, so the caller can simply carry on without it."""
    try:
        return evaluate(expression, requested_figures(question))
    except NotArithmetic:
        return None
