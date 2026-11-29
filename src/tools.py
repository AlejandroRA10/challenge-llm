"""
Herramientas deterministas del agente (src/tools.py).

Implementan las 5 primitivas recomendadas en docs/GUIA_DIDACTICA.md (sección 3) más una
regla de abstención por años faltantes:

  - inspect_table                         -> vista alineada de la tabla (fila -> columna: valor)
  - search_notes                          -> párrafos más relevantes para la pregunta
  - safe_calculate                        -> calculadora aritmética segura vía AST (sin eval)
  - detect_scale_hint                     -> escala probable de la respuesta
  - verify_operands_grounded_in_evidence  -> chequea que cada número de la fórmula exista en la evidencia
  - missing_question_years                -> años que pide la pregunta y no aparecen en la tabla

Ninguna llama al LLM: son código puro, rápido y reproducible.
"""

from __future__ import annotations

import ast
import math
import operator
import re
from typing import Any, Iterable

# --------------------------------------------------------------------------------------------
# Utilidades de números
# --------------------------------------------------------------------------------------------

_YEAR_RE = re.compile(r"(?<!\d)(?:19|20)\d\d(?!\d)")
_NUM_RE = re.compile(r"\(?-?\$?\s?\d[\d,]*(?:\.\d+)?\)?%?")

STOPWORDS = {
    "the", "a", "an", "of", "in", "on", "at", "to", "for", "from", "and", "or", "by", "with",
    "what", "was", "is", "are", "were", "how", "much", "many", "which", "between", "as", "be",
    "change", "percentage", "difference", "total", "average", "sum", "value", "amount", "year",
    "years", "ratio", "its", "their", "this", "that", "these", "those", "did", "does", "do",
}


def parse_number(cell: str) -> float | None:
    """Convierte una celda contable a float: '1,234.5' -> 1234.5, '(45)' -> -45, '$ 3.2' -> 3.2,
    '12%' -> 12.0. Devuelve None si la celda no es un número."""
    if cell is None:
        return None
    s = str(cell).strip()
    if not s or s in {"-", "—", "–", "n/a", "N/A", "nm", "NM"}:
        return None
    negative = s.startswith("(") and s.endswith(")")
    s = s.strip("()").replace("$", "").replace("€", "").replace("£", "").replace("%", "")
    s = s.replace(",", "").replace(" ", "").strip()
    if s.startswith("−") or s.startswith("–"):
        s = "-" + s[1:]
    try:
        value = float(s)
    except ValueError:
        return None
    return -value if negative else value


def numbers_in_text(text: str) -> list[float]:
    """Extrae todos los números de un texto libre (párrafos o celdas)."""
    out: list[float] = []
    for raw in re.findall(r"-?\d[\d,]*(?:\.\d+)?", text or ""):
        try:
            out.append(float(raw.replace(",", "")))
        except ValueError:
            continue
    return out


def _is_year_like(value: str) -> bool:
    return bool(re.fullmatch(r"(?:19|20)\d\d", value.strip()))


# --------------------------------------------------------------------------------------------
# 3.1 inspect_table
# --------------------------------------------------------------------------------------------

def _header_count(table: list[list[str]]) -> int:
    """1 o 2 filas de encabezado: si la fila 1 ya tiene >= 2 montos (sin contar años), es dato."""
    if len(table) < 2:
        return 1
    numeric = sum(
        1 for c in table[1][1:] if parse_number(c) is not None and not _is_year_like(str(c))
    )
    return 1 if numeric >= 2 else 2


def column_names(table: list[list[str]]) -> list[str]:
    """Nombre completo de cada columna combinando las filas de encabezado."""
    hc = _header_count(table)
    width = max(len(r) for r in table)
    names = []
    for j in range(width):
        parts = [str(table[i][j]).strip() for i in range(min(hc, len(table))) if j < len(table[i])]
        parts = [p for p in parts if p]
        names.append(" / ".join(dict.fromkeys(parts)) or f"col{j}")
    return names


def _tokens(text: str) -> list[str]:
    return [t for t in re.findall(r"[a-z0-9]+", (text or "").lower()) if len(t) > 1 and t not in STOPWORDS]


def inspect_table(table: list[list[str]], row_query: str | None = None, max_rows: int = 45) -> str:
    """Tabla en Markdown + vista explícita 'fila -> columna: valor' para no confundir columnas."""
    if not table:
        return "EMPTY_TABLE"
    hc = _header_count(table)
    width = max(len(r) for r in table)
    rows = [list(r) + [""] * (width - len(r)) for r in table]
    header, body = rows[:hc], rows[hc:]

    if row_query:
        toks = _tokens(row_query)
        if toks:
            filtered = [r for r in body if any(t in " ".join(r).lower() for t in toks)]
            if filtered:
                body = filtered

    md = ["| " + " | ".join(h or " " for h in r) + " |" for r in header]
    md.insert(1, "|" + "---|" * width)
    md += ["| " + " | ".join(c or " " for c in r) + " |" for r in body[:max_rows]]

    names = column_names(table)
    aligned = ["[Alineación columna=valor por fila]"]
    for r in body[:25]:
        label = r[0].strip() or "(sin etiqueta)"
        cells = [f"{names[j]}: {r[j]}" for j in range(1, width) if str(r[j]).strip()]
        if cells:
            aligned.append(f"- {label} -> " + " | ".join(cells))
        else:
            aligned.append(f"- {label} (sección)")
    return "\n".join(md) + "\n\n" + "\n".join(aligned)


# --------------------------------------------------------------------------------------------
# 3.2 search_notes
# --------------------------------------------------------------------------------------------

def search_notes(paragraphs: Iterable[Any], query: str, top_k: int = 5) -> str:
    """Los top_k párrafos más relevantes, devueltos en su orden original."""
    paras = [(p.index, p.text) if hasattr(p, "index") else (p["index"], p["text"]) for p in paragraphs]
    if not paras:
        return "NO_PARAGRAPHS_AVAILABLE"
    q_tokens = _tokens(query)
    scored = []
    for idx, text in paras:
        words = set(re.findall(r"[a-z0-9]+", text.lower()))
        low = text.lower()
        score = 0.0
        for qt in q_tokens:
            if qt in words:
                score += 2.5 if _is_year_like(qt) else (1.5 if len(qt) >= 6 else 1.0)
            elif qt in low:
                score += 0.5
        scored.append((score, idx, text))
    best = sorted(scored, key=lambda x: (-x[0], x[1]))[:top_k]
    best.sort(key=lambda x: x[1])
    return "\n".join(f"[Paragraph {i}] {t}" for _, i, t in best)


# --------------------------------------------------------------------------------------------
# 3.3 safe_calculate
# --------------------------------------------------------------------------------------------

_BIN_OPS = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
    ast.Pow: operator.pow,
}
_UNARY_OPS = {ast.UAdd: operator.pos, ast.USub: operator.neg}
_FUNCS = {"abs": abs, "round": round, "min": min, "max": max}


def clean_expression(expression: str) -> str:
    expr = (expression or "").strip()
    expr = expr.replace("[", "(").replace("]", ")").replace("×", "*").replace("÷", "/")
    expr = expr.replace("−", "-").replace("–", "-")
    expr = re.sub(r"[$€£%]", "", expr)
    expr = re.sub(r"(?<=\d),(?=\d{3}(?!\d))", "", expr)  # 1,234.5 -> 1234.5 (respeta min(a, b))
    return expr


def safe_calculate(expression: str) -> float:
    """Evalúa una expresión aritmética de forma segura. Lanza ValueError si no es válida."""
    expr = clean_expression(expression)
    if not expr:
        raise ValueError("Expresión vacía.")
    try:
        tree = ast.parse(expr, mode="eval")
    except SyntaxError as exc:
        raise ValueError(f"Sintaxis inválida: {expr}") from exc

    def ev(node: ast.AST) -> float:
        if isinstance(node, ast.Expression):
            return ev(node.body)
        if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)):
            return float(node.value)
        if isinstance(node, ast.UnaryOp) and type(node.op) in _UNARY_OPS:
            return _UNARY_OPS[type(node.op)](ev(node.operand))
        if isinstance(node, ast.BinOp) and type(node.op) in _BIN_OPS:
            left, right = ev(node.left), ev(node.right)
            if isinstance(node.op, ast.Div) and abs(right) < 1e-12:
                raise ValueError("División por cero.")
            if isinstance(node.op, ast.Pow) and abs(right) > 10:
                raise ValueError("Exponente demasiado grande.")
            return _BIN_OPS[type(node.op)](left, right)
        if (
            isinstance(node, ast.Call)
            and isinstance(node.func, ast.Name)
            and node.func.id in _FUNCS
            and not node.keywords
        ):
            args = [ev(a) for a in node.args]
            return float(_FUNCS[node.func.id](*args))
        raise ValueError(f"Operación no permitida: {ast.dump(node)[:60]}")

    result = ev(tree)
    if math.isnan(result) or math.isinf(result):
        raise ValueError("Resultado no finito.")
    return round(result, 6)


# --------------------------------------------------------------------------------------------
# 3.4 detect_scale_hint
# --------------------------------------------------------------------------------------------

_PERCENT_Q = re.compile(r"percent|%|\bmargin\b|\brate\b|\bproportion\b(?! of)", re.I)
_UNITLESS_Q = re.compile(
    r"per (?:basic |diluted |common |ordinary )*share|share price|exercise price|price of|\bratio of\b|proportion of",
    re.I,
)
_CUR = r"(?:[$£€¥]|usd|us\$|eur|gbp|rmb|a\$|c\$)"
_SCALE_PATTERNS = [
    ("billion", re.compile(rf"in billions?|{_CUR}\s?(?:bn|b|billions?)\b|\(\s*billions?\s*\)", re.I)),
    ("million", re.compile(rf"in millions?|{_CUR}\s?(?:mm|m|mn|millions?)\b|\(\s*millions?\s*\)|millions of", re.I)),
    ("thousand", re.compile(rf"in thousands?|{_CUR}\s?'?000s?|\(?\s*'?000'?s?\s*\)|\(\s*thousands?\s*\)|thousands of|'000", re.I)),
]


def _norm_quotes(text: str) -> str:
    return re.sub(r"[‘’´`]", "'", text or "")


def _thousands_by_cross_reference(table: list[list[str]], notes_text: str) -> bool:
    """True si las notas citan como 'X million' montos que en la tabla figuran como X*1000
    (ej. tabla '$24,193' y nota '$24.2 million'): la tabla está en miles aunque no lo declare."""
    table_vals = [abs(v) for r in table for c in r if (v := parse_number(c)) is not None and abs(v) >= 1000]
    mentions = [float(m) for m in re.findall(r"(\d+(?:\.\d+)?)\s*million", notes_text, re.I)]
    hits = 0
    for m in mentions:
        if m >= 1 and any(abs(tv / 1000 - m) <= max(0.051, m * 0.002) for tv in table_vals):
            hits += 1
    return hits >= 1


def detect_scale_hint(table: list[list[str]], paragraphs: Iterable[Any], question: str) -> str | None:
    """Escala probable de la respuesta: 'percent', 'thousand', 'million', 'billion' o None."""
    q = question or ""
    if _PERCENT_Q.search(q) and not re.search(r"percentage points?|basis points?", q, re.I):
        return "percent"
    if _UNITLESS_Q.search(q):
        return None

    header_text = _norm_quotes(" ".join(" ".join(map(str, r)) for r in table[:3]))
    notes_text = _norm_quotes(" ".join(p.text if hasattr(p, "text") else p["text"] for p in paragraphs))

    for scale, pat in _SCALE_PATTERNS:
        if pat.search(header_text):
            return scale
    if _thousands_by_cross_reference(table, notes_text):
        return "thousand"
    for scale, pat in _SCALE_PATTERNS:
        if pat.search(notes_text):
            return scale
    for scale in ("billion", "million", "thousand"):
        if re.search(scale, q + " " + header_text, re.I):
            return scale
    for scale in ("billion", "million", "thousand"):
        if re.search(scale, notes_text, re.I):
            return scale
    return None


# --------------------------------------------------------------------------------------------
# 3.5 verify_operands_grounded_in_evidence
# --------------------------------------------------------------------------------------------

FORMULA_CONSTANTS = {0, 1, 2, 3, 4, 5, 10, 12, 100, 360, 365, 1000}


def evidence_numbers(table: list[list[str]], paragraphs: Iterable[Any]) -> set[float]:
    values: set[float] = set()
    for row in table:
        for cell in row:
            v = parse_number(cell)
            if v is not None:
                values.add(abs(v))
            for n in numbers_in_text(str(cell)):
                values.add(abs(n))
    for p in paragraphs:
        text = p.text if hasattr(p, "text") else p["text"]
        for n in numbers_in_text(text):
            values.add(abs(n))
    return values


def verify_operands_grounded_in_evidence(
    expression: str, table: list[list[str]], paragraphs: Iterable[Any]
) -> tuple[bool, list[str]]:
    """(True, []) si cada número de la fórmula aparece en la tabla o en las notas."""
    expr = clean_expression(expression)
    evidence = evidence_numbers(table, paragraphs)
    ungrounded: list[str] = []
    for raw in re.findall(r"\d+(?:\.\d+)?", expr):
        val = float(raw)
        if val in FORMULA_CONSTANTS:
            continue
        if not any(abs(val - e) <= 1e-4 for e in evidence):
            ungrounded.append(raw)
    return (len(ungrounded) == 0, ungrounded)


# --------------------------------------------------------------------------------------------
# Regla de abstención: años que la pregunta pide y la tabla no tiene
# --------------------------------------------------------------------------------------------

def missing_question_years(question: str, table: list[list[str]]) -> list[str]:
    """Años de la pregunta ausentes en toda la tabla. En dev_set.json detecta 13 de los 15 casos
    ABSTAIN (columna del año amputada) con 2 falsos positivos sobre 135 casos resolubles."""
    q_years = set(_YEAR_RE.findall(question or ""))
    table_years = set(_YEAR_RE.findall(" ".join(" ".join(map(str, r)) for r in table)))
    return sorted(q_years - table_years)
