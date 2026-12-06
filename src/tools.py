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
  - review_answer                         -> controles de la fórmula del modelo (Parte 2): columna del
                                             año pedido, filas enumeradas en la pregunta, agregados
                                             respondidos con un solo número y filas repetidas con la
                                             misma fecha
  - refine_scale_from_expression          -> escala percent si la fórmula es una razón × 100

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


def _table_too_big_for_millions(table: list[list[str]], notes_text: str) -> bool:
    """Parte 2 (dev_093). La tabla no declara escala y la única pista son montos 'X million' de las
    notas. Si la tabla estuviera en millones, su celda más grande sería más de 50 veces el monto
    más grande que citan las notas, lo que no es coherente: la tabla está en miles."""
    mentions = [float(m) for m in re.findall(r"(\d+(?:\.\d+)?)\s*million", notes_text, re.I)]
    if not mentions or re.search(r"billion", notes_text, re.I):
        return False
    table_vals = [abs(v) for r in table[1:] for c in r[1:]
                  if (v := parse_number(c)) is not None and not _is_year_like(str(c))]
    if not table_vals:
        return False
    return max(table_vals) >= 1000 and max(table_vals) > 50 * max(mentions)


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
            if scale == "million" and _table_too_big_for_millions(table, notes_text):
                return "thousand"
            return scale
    for scale in ("billion", "million", "thousand"):
        if re.search(scale, q + " " + header_text, re.I):
            return scale
    for scale in ("billion", "million", "thousand"):
        if re.search(scale, notes_text, re.I):
            if scale == "million" and _table_too_big_for_millions(table, notes_text):
                return "thousand"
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
    table_text = " ".join(" ".join(map(str, r)) for r in table)
    table_years = set(_YEAR_RE.findall(table_text))
    missing = q_years - table_years
    # Parte 2 (dev_109): "end of period" del año Y = saldo inicial del año Y+1. Si la pregunta pide
    # el saldo FINAL y la tabla tiene una columna de saldo inicial de Y+1 ("Beginning of Period
    # (1/1/19)", "January 1, 2019"), el año Y sí está en la tabla.
    if missing and re.search(r"\bend of (?:the )?(?:period|year)\b|\bending balance\b|\bclosing balance\b",
                             question or "", re.I):
        for y in sorted(missing):
            nxt = str(int(y) + 1)
            opening = re.search(rf"\b1/1/(?:{nxt}|{nxt[2:]})\b|january 1,? {nxt}", table_text, re.I)
            if nxt in table_years and opening and re.search(r"\bbeginning\b|\bopening\b", table_text, re.I):
                missing.discard(y)
    return sorted(missing)


# --------------------------------------------------------------------------------------------
# Parte 2: controles de la fórmula que propone el modelo (review_answer)
# --------------------------------------------------------------------------------------------
# Medidos sobre los 150 casos de dev_set.json con scripts/test_offline.py:
#   - con la fórmula correcta (oráculo) no marcan ningún caso  -> no cuestan puntos;
#   - con las fórmulas reales de Qwen (--replay) marcan 4 errores y ningún acierto.
# Si un control marca la fórmula, el agente le pide al modelo que la corrija UNA vez y, si sigue
# mal, se abstiene (0 puntos en lugar de -1).

_AGG_Q = re.compile(r"\b(total|sum|average|mean|combined|cumulative|aggregate|overall)\b", re.I)
_CHANGE_Q = re.compile(r"\b(change|increase|decrease|growth|grew|difference|declin\w*|variation)\b", re.I)
_AVG_Q = re.compile(r"\b(average|mean)\b", re.I)
_LIST_AGG_Q = re.compile(r"\b(sum|average|mean|combined)\b|\btotal\b.*\b(all|both)\b|\ball the\b", re.I)


def _expression_operands(expression: str) -> list[float]:
    """Números de la fórmula sin las constantes típicas (100, 2, 12...)."""
    return [float(n) for n in re.findall(r"\d+(?:\.\d+)?", clean_expression(expression))
            if float(n) not in FORMULA_CONSTANTS]


def year_of_columns(table: list[list[str]]) -> list[set[str]]:
    """Años de cada columna según el encabezado. Una columna sin año a la derecha de una con año
    lo hereda si es una celda fusionada (ej. '2019' | '' con subcolumnas 'M' y '$M')."""
    if not table:
        return []
    hc = _header_count(table)
    names = column_names(table)
    width = max(len(r) for r in table)
    years = [set(_YEAR_RE.findall(names[j])) if j > 0 else set() for j in range(width)]

    def top(j: int) -> list[str]:
        return [str(table[i][j]).strip() if j < len(table[i]) else "" for i in range(min(hc, len(table)))]

    for j in range(2, width):
        if not years[j] and len(years[j - 1]) == 1:
            if any(_YEAR_RE.search(t) for t in top(j - 1)) and not any(_YEAR_RE.search(t) for t in top(j)):
                years[j] = set(years[j - 1])
    return years


def check_year_columns(question: str, expression: str, table: list[list[str]],
                       paragraphs: Iterable[Any]) -> list[str]:
    """Cada operando que sale de una columna de año tiene que salir de un año que pide la pregunta.
    'change between 2017 and 2019' -> solo 2017 y 2019; 'total ... between 2017 and 2019' -> 2017-2019.
    Ataca dev_019 y dev_056 (el modelo tomó la columna 2018)."""
    q_years = sorted(set(_YEAR_RE.findall(question or "")))
    col_years = year_of_columns(table)
    if not q_years or not col_years or not set(q_years) <= set().union(*col_years):
        return []
    if len(q_years) == 1:
        if _CHANGE_Q.search(question):
            return []  # "change in 2019" compara contra el año anterior: no se controla
        allowed = set(q_years)
    else:
        is_agg = bool(_AGG_Q.search(question)) and (not _CHANGE_Q.search(question) or bool(_AVG_Q.search(question)))
        lo, hi = int(q_years[0]), int(q_years[-1])
        allowed = {str(y) for y in range(lo, hi + 1)} if is_agg else set(q_years)

    notes_nums = set()
    for p in paragraphs:
        notes_nums |= {abs(n) for n in numbers_in_text(p.text if hasattr(p, "text") else p["text"])}
    hc = _header_count(table)
    problems: list[str] = []
    for v in dict.fromkeys(_expression_operands(expression)):
        if v in notes_nums:
            continue  # puede venir de las notas: no se puede decidir
        cols = {j for r in table[hc:] for j, c in enumerate(r)
                if j > 0 and (pv := parse_number(c)) is not None and abs(abs(pv) - v) < 1e-9}
        ycols = [j for j in cols if col_years[j]]
        if not ycols or len(ycols) < len(cols):
            continue  # aparece en una columna sin año: ambiguo
        if all(not (col_years[j] & allowed) for j in ycols):
            found = sorted(set().union(*(col_years[j] for j in ycols)))
            problems.append(f"{v:g} comes from the {'/'.join(found)} column, but the question asks about "
                            f"{', '.join(sorted(allowed))}")
    return problems


def _label_tokens(label: str) -> set[str]:
    return set(_tokens(re.sub(r"\(.*?\)", " ", label or "")))


def check_listed_rows(question: str, expression: str, table: list[list[str]]) -> list[str]:
    """Si la pregunta enumera una fila con 'and'/'plus' ('land and leasehold improvements'),
    esa fila tiene que aportar un operando. Ataca dev_041 (sumó solo 'Land')."""
    if not table:
        return []
    hc = _header_count(table)
    nums = {abs(v) for v in _expression_operands(expression)} | {
        abs(float(n)) for n in re.findall(r"\d+(?:\.\d+)?", clean_expression(expression))}
    q_tokens = set(_tokens(question))
    q_norm = " ".join(re.findall(r"[a-z0-9]+", (question or "").lower()))
    rows = []
    for r in table[hc:]:
        label = str(r[0]).strip()
        vals = {abs(v) for c in r[1:] if (v := parse_number(c)) is not None}
        rows.append((label, _label_tokens(label), vals))
    used = [t for _, t, v in rows if t and v & nums]
    named = [(lab, t, v) for lab, t, v in rows if t and v and t <= q_tokens]
    named_tokens = [t for _, t, _ in named]
    problems: list[str] = []
    for label, toks, vals in named:
        if vals & nums or any(t == toks for t in used) or any(toks < t for t in used + named_tokens):
            continue
        core = " ".join(re.findall(r"[a-z0-9]+", re.sub(r"\(.*?\)", " ", label.lower())))
        if core and re.search(rf"\b(?:and|plus) {re.escape(core)}\b|\b{re.escape(core)} (?:and|plus)\b", q_norm):
            problems.append(f"the question lists the row '{label}' but no value of that row is used")
    return problems


def check_single_number_aggregate(question: str, expression: str) -> list[str]:
    """'sum / average / total of all ...' necesita más de un número. Ataca dev_134 (respondió con
    una sola celda porque faltaba el rubro: lo correcto era abstenerse)."""
    if not _LIST_AGG_Q.search(question or ""):
        return []
    nums = {abs(float(n)) for n in re.findall(r"\d+(?:\.\d+)?", clean_expression(expression)) if float(n) != 100}
    if len(nums) <= 1:
        return ["the question asks for a sum/average of several items but the expression has a single number; "
                "if the items are not in the evidence, answer ABSTAIN"]
    return []


_DATE_LABEL = re.compile(
    r"^(?:jan|feb|mar|apr|may|jun|jul|aug|sep|sept|oct|nov|dec)[a-z]*\.?\s*[-/ ]?\s*(?:19|20)?\d\d$", re.I)


def check_repeated_date_rows(question: str, expression: str, table: list[list[str]]) -> list[str]:
    """Si la tabla tiene varias filas con la MISMA fecha como rótulo ('Jun-2018' dos veces: dos emisiones
    de la misma fecha) y la pregunta nombra esa fecha, hay que usar todas esas filas (sumarlas), no una
    sola. Ataca dev_040 y dev_088. Solo rótulos que son fechas: con rótulos comunes ('Other', 'Total')
    la versión general marcaba 8 fórmulas correctas."""
    if not table:
        return []
    hc = _header_count(table)
    nums = {abs(float(n)) for n in re.findall(r"\d+(?:\.\d+)?", clean_expression(expression))}
    q = re.sub(r"\s+", "", (question or "").lower())
    groups: dict[str, list[set[float]]] = {}
    for r in table[hc:]:
        label = str(r[0]).strip()
        vals = {abs(v) for c in r[1:] if (v := parse_number(c)) is not None and not _is_year_like(str(c))}
        if label and vals and _DATE_LABEL.match(label):
            groups.setdefault(label, []).append(vals)
    problems: list[str] = []
    for label, vals_list in groups.items():
        if len(vals_list) < 2 or re.sub(r"\s+", "", label.lower()) not in q:
            continue
        used = [bool(v & nums) for v in vals_list]
        if any(used) and not all(used):
            problems.append(f"the table has {len(vals_list)} rows labeled '{label}': the question about '{label}' "
                            "must use all of them (add them up), not only one")
    return problems


def refine_scale_from_expression(scale: str | None, expression: str) -> str | None:
    """Si la fórmula es una razón multiplicada por 100 ((a - b) / b * 100, a / b * 100), el resultado
    está en porcentaje aunque la pregunta no diga 'percent' (dev_091). En dev_set.json las 46 fórmulas
    correctas con esa forma tienen escala percent."""
    expr = clean_expression(expression)
    if scale != "percent" and re.search(r"/.*\*\s*100(?:\.0+)?\s*\)?\s*$|^\(?\s*100(?:\.0+)?\s*\*.*/", expr):
        return "percent"
    return scale


def review_answer(question: str, expression: str, table: list[list[str]],
                  paragraphs: Iterable[Any]) -> list[str]:
    """Todos los controles de la Parte 2. Lista vacía = la fórmula pasa."""
    paragraphs = list(paragraphs)
    return (check_year_columns(question, expression, table, paragraphs)
            + check_listed_rows(question, expression, table)
            + check_single_number_aggregate(question, expression)
            + check_repeated_date_rows(question, expression, table))
