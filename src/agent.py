"""
Agente del equipo (src/agent.py) — Nivel 1 con guardrails y un reintento.

Flujo de `solve(case_input)`:
  1. Herramientas deterministas: inspect_table, search_notes, detect_scale_hint y la regla de
     años faltantes (missing_question_years).
  2. Una llamada al LLM que devuelve JSON: veredicto + expresión aritmética con números literales.
  3. Guardrail: cada número de la expresión tiene que existir en la tabla o en las notas.
     Si no, se le devuelve el error al LLM UNA vez para que corrija o se abstenga.
  3b. Auditor (LLM-as-judge, Clase 4): una segunda llamada revisa fila, año, cantidad de
     operandos, orden de la resta y fórmula; confirma, corrige o se abstiene. Apagado por defecto; AUDITOR=1 lo prende.
  4. safe_calculate hace la cuenta (el LLM nunca calcula).
  5. Se arma y valida el CaseOutput. Ante cualquier duda o error: ABSTAIN (0 puntos, nunca -1).
"""

from __future__ import annotations

import json
import os
import re
import time
from typing import Any

try:
    from .schemas import CaseInput, CaseOutput, ExecutionStep, TokenUsage, Verdict
    from . import llm
    from .tools import (
        clean_expression,
        detect_scale_hint,
        inspect_table,
        missing_question_years,
        parse_number,
        refine_scale_from_expression,
        review_answer,
        safe_calculate,
        search_notes,
        verify_operands_grounded_in_evidence,
    )
except ImportError:  # ejecución como script dentro de src/
    from schemas import CaseInput, CaseOutput, ExecutionStep, TokenUsage, Verdict
    import llm
    from tools import (
        clean_expression,
        detect_scale_hint,
        inspect_table,
        missing_question_years,
        parse_number,
        refine_scale_from_expression,
        review_answer,
        safe_calculate,
        search_notes,
        verify_operands_grounded_in_evidence,
    )

TIME_BUDGET_S = 75  # el evaluador corta a los 90 s por caso
# Medido el 29/11 con Qwen 7B en 150 casos: sin auditor +95 (8,4 s/caso); auditor original +76;
# auditor arreglado +90 (22,3 s/caso). El auditor queda APAGADO por defecto; AUDITOR=1 lo prende.
AUDITOR_ENABLED = os.getenv("AUDITOR", "0") == "1"

SYSTEM_PROMPT = """You are a meticulous financial analyst answering a question about a 10-K style table and its notes.
You NEVER do arithmetic yourself: you write an arithmetic expression that a calculator will execute.

Rules:
- Use ONLY numbers that appear literally in the TABLE or NOTES. Write them without thousands separators (1,234.5 -> 1234.5). A value shown as (123) in the table is negative: write -123.
- Read the [Alineación columna=valor por fila] block to pick the right row AND the right column (year). Check both for every operand.
- If the row/item the question names does not exist in the table or notes, answer ABSTAIN even if similar numbers appear elsewhere.

How to read the question (follow exactly):
- "change" / "difference" / "increase" / "increase / (decrease)" between years = LATER year value - EARLIER year value, unless the question names the order explicitly ("difference between A and B" = A - B).
- If the values are ALREADY percentages or rates (margin %, interest rate, % of sales), "change" or "absolute percentage change" is a plain subtraction: 4.7 - 5.3. Do NOT divide.
- "percentage change" / "% change" / "growth rate" of an amount (not a rate) = (later - earlier) / earlier * 100.
- "proportion" / "ratio" / "what fraction" = part / total, WITHOUT * 100.
- "as a percentage of" / "what percentage" = part / total * 100.
- "average" of N values = (v1 + ... + vN) / N. "average increase between 2018 and 2019" = average of the 2018 and 2019 values.
- "total ... between 2017 to 2019" or "in 2019 and 2018" = sum of EVERY year in that range (2017 + 2018 + 2019). Count the years: one operand per year.
- "due within 5 years" = sum of every bucket up to 5 years (e.g. less than 1 year + 1-3 years + 3-5 years). Never include "more than 5 years" nor the Total column.
- Keep the table's own units: do NOT convert thousands/millions; the calculator handles the scale.
- If ANY value needed is missing from the evidence (for example the requested year column does not exist), answer ABSTAIN. Guessing is penalized much more than abstaining.

Examples:
- "What is the increase / (decrease) in the Adjusted EBITDA margin from 2018 to 2019?" (margin 2019 = 4.7%, 2018 = 5.3%) -> "4.7 - 5.3"
- "What is the proportion of PP&E over total assets in 2018?" -> "2641 / 3025"
- "What is the percentage change in revenue between 2018 and 2019?" -> "(1200 - 1000) / 1000 * 100"
- "What is the total cash provided by all activities between 2017 to 2019?" -> "5121 + (-5946) + 17592"

Reply with a single JSON object and nothing else:
{"verdict": "SOLVED" or "ABSTAIN",
 "operands": [{"label": "row name | column (year)", "value": "number as used"}],
 "expression": "arithmetic expression using only those numbers, or empty if ABSTAIN",
 "reason": "one short sentence"}"""

AUDITOR_PROMPT = """You are a strict reviewer (auditor) of another analyst's answer to a question about a 10-K style table.
The analyst wrote an arithmetic expression; a calculator will execute it. Check it carefully, one item at a time:
1. ROW: every operand comes from the row/item the question names (not a neighbour row, not a subtotal or total unless asked).
2. COLUMN: every operand comes from the year/period the question names. Use the [Alineación columna=valor por fila] block.
3. COUNT: there is one operand for EACH year/period/bucket the question covers (e.g. "between 2017 to 2019" needs 3 values; "within 5 years" needs every bucket up to 5 years).
4. ORDER: "change from A to B" / "between A and B" (years) = later - earlier. "difference between X and Y" (items) = X - Y.
5. FORMULA: values that are already % or rates -> plain subtraction for "change". "percentage change" of amounts -> (new - old) / old * 100. "proportion"/"ratio" -> a / b without * 100. "as a percentage of" -> a / b * 100.
6. EXISTENCE: if the row/item the question asks about is NOT in the table or notes, the answer must be ABSTAIN.

If everything is right, return the SAME expression. If something is wrong, return the corrected expression using only literal numbers from the evidence.
Reply with a single JSON object and nothing else:
{"verdict": "SOLVED" or "ABSTAIN",
 "operands": [{"label": "row name | column (year)", "value": "number as used"}],
 "expression": "final arithmetic expression, or empty if ABSTAIN",
 "missing_item": true or false,
 "reason": "one short sentence: what you checked or fixed"}"""


def _user_prompt(case: CaseInput, table_view: str, notes_view: str, scale_hint: str | None,
                 missing_years: list[str]) -> str:
    warning = ""
    if missing_years:
        warning = (f"\nWARNING: the question mentions {', '.join(missing_years)} but that year does not "
                   "appear anywhere in the table.\n")
    return (
        f"QUESTION: {case.question}\n\n"
        f"TABLE:\n{table_view}\n\n"
        f"NOTES:\n{notes_view}\n\n"
        f"Expected scale of the answer (computed by code): {scale_hint or 'none (plain units)'}\n"
        f"{warning}\nReturn the JSON now."
    )


def _parse_json(text: str) -> dict[str, Any]:
    text = (text or "").strip()
    text = re.sub(r"^```(?:json)?|```$", "", text, flags=re.M).strip()
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        match = re.search(r"\{.*\}", text, re.S)
        if match:
            return json.loads(match.group(0))
        raise


def _operands_are_percent_cells(expression: str, case: CaseInput) -> bool:
    """True si todos los operandos vienen de celdas con '%' (ej. tasas de volatilidad):
    entonces la respuesta está en puntos porcentuales aunque la pregunta diga 'change'."""
    pct_values = set()
    for row in case.table:
        for cell in row:
            if "%" in str(cell):
                for n in re.findall(r"\d+(?:\.\d+)?", str(cell).replace(",", "")):
                    pct_values.add(float(n))
    nums = [float(n) for n in re.findall(r"\d+(?:\.\d+)?", clean_expression(expression))]
    nums = [n for n in nums if n not in {1, 2, 3, 100}]
    return bool(nums) and all(any(abs(n - p) < 1e-6 for p in pct_values) for n in nums)


def _auditor_prompt(case: CaseInput, table_view: str, notes_view: str, scale_hint: str | None,
                    answer: dict[str, Any], expression: str) -> str:
    operands = answer.get("operands") or []
    return (
        f"QUESTION: {case.question}\n\n"
        f"TABLE:\n{table_view}\n\n"
        f"NOTES:\n{notes_view}\n\n"
        f"Expected scale of the answer (computed by code): {scale_hint or 'none (plain units)'}\n\n"
        f"ANALYST OPERANDS: {json.dumps(operands, ensure_ascii=False)}\n"
        f"ANALYST EXPRESSION: {expression}\n\n"
        "Audit it and return the JSON now."
    )


def _estimate_prompt_tokens(messages: list[dict[str, str]]) -> int:
    """Estimación de tokens enviados cuando la llamada falla y no hay usage real (~4 caracteres por token)."""
    chars = sum(len(str(m.get("content", ""))) for m in messages)
    return max(1, (chars + 3) // 4)


class _Run:
    """Acumula traza y telemetría de un caso."""

    def __init__(self) -> None:
        self.trace: list[ExecutionStep] = []
        self.prompt_tokens = 0
        self.completion_tokens = 0
        self.llm_calls = 0

    def step(self, tool: str, tool_input: Any, tool_output: Any) -> None:
        self.trace.append(ExecutionStep(
            step_index=len(self.trace) + 1,
            tool_name=tool,
            tool_input=tool_input if isinstance(tool_input, (str, dict)) else str(tool_input),
            tool_output=str(tool_output)[:2000],
        ))

    def ask(self, messages: list[dict[str, str]]) -> dict[str, Any]:
        # La llamada se cuenta SIEMPRE, aunque falle (timeout, error de red): el pedido se envió.
        # Sin esto el caso queda con usage = {0, 0, llm_calls: 0} y el evaluador lo marca como
        # anomalía de telemetría (total_tokens < 50 o llm_calls < 1).
        self.llm_calls += 1
        try:
            text, p, c = llm.chat_json(messages)
        except Exception as exc:
            estimated = _estimate_prompt_tokens(messages)
            self.prompt_tokens += estimated
            self.step("llm_error", {"llm_call": self.llm_calls},
                      f"{type(exc).__name__}: {exc} (prompt_tokens estimados: {estimated})")
            raise
        self.prompt_tokens += p
        self.completion_tokens += c
        return _parse_json(text)

    def usage(self) -> TokenUsage:
        return TokenUsage(
            prompt_tokens=self.prompt_tokens,
            completion_tokens=self.completion_tokens,
            total_tokens=self.prompt_tokens + self.completion_tokens,
            llm_calls=self.llm_calls,
        )


def _abstain(case: CaseInput, run: _Run, reason: str) -> CaseOutput:
    return CaseOutput(
        case_id=case.case_id,
        verdict=Verdict.ABSTAIN,
        primary_value=None,
        scale=None,
        derivation=f"ABSTAIN: {reason}"[:1000],
        execution_trace=run.trace,
        usage=run.usage(),
    )


def _count_numbers(expression: str) -> int:
    """Cantidad de números DISTINTOS en la expresión (sin contar el 100 de un porcentaje)."""
    nums = re.findall(r"\d+(?:\.\d+)?", clean_expression(expression))
    return len({float(n) for n in nums if float(n) != 100})


def _audit(case: CaseInput, run: _Run, table_view: str, notes_view: str, scale_hint: str | None,
           answer: dict[str, Any], expression: str) -> tuple[str, str | None]:
    """Devuelve (expresión final, motivo de abstención o None).

    Política conservadora: el auditor solo puede (a) confirmar, (b) corregir con números que
    existan en la evidencia y que se puedan calcular, o (c) abstenerse si marca que el rubro
    de la pregunta no existe. Cualquier otra cosa -> se queda la respuesta original.
    """
    messages = [
        {"role": "system", "content": AUDITOR_PROMPT},
        {"role": "user", "content": _auditor_prompt(case, table_view, notes_view, scale_hint, answer, expression)},
    ]
    try:
        review = run.ask(messages)
    except Exception as exc:
        run.step("auditor", {"expression": expression}, f"sin cambios (error {type(exc).__name__})")
        return expression, None

    verdict = str(review.get("verdict", "")).upper()
    if verdict == "ABSTAIN":
        if review.get("missing_item") is True:
            run.step("auditor", {"expression": expression}, f"ABSTAIN: {review.get('reason', '')}")
            return expression, f"el auditor no encontró en la evidencia el rubro que pide la pregunta ({review.get('reason', '')})."
        run.step("auditor", {"expression": expression}, "ABSTAIN sin rubro faltante: se mantiene la respuesta")
        return expression, None

    new_expr = str(review.get("expression") or "").strip()
    if not new_expr or clean_expression(new_expr) == clean_expression(expression):
        run.step("auditor", {"expression": expression}, f"OK: {review.get('reason', '')}")
        return expression, None

    # Medido el 29/11 (150 casos, Qwen 7B): el auditor a veces "corrige" devolviendo un solo
    # operando o el resultado (ej. "3574 - 3497" -> "3574"). Eso rompió 8 respuestas. Regla dura:
    # la corrección tiene que seguir siendo una fórmula y no puede tener menos números distintos.
    n_old, n_new = _count_numbers(expression), _count_numbers(new_expr)
    if n_new < 2 or n_new < n_old:
        run.step("auditor", {"expression": expression, "propuesta": new_expr},
                 f"corrección descartada (tiene {n_new} número(s), la original {n_old})")
        return expression, None
    try:
        if abs(safe_calculate(new_expr) - safe_calculate(expression)) < 1e-9:
            run.step("auditor", {"expression": expression}, "OK: misma cuenta")
            return expression, None
    except ValueError:
        pass

    grounded, missing = verify_operands_grounded_in_evidence(new_expr, case.table, case.paragraphs)
    if not grounded:
        run.step("auditor", {"expression": expression, "propuesta": new_expr},
                 f"corrección descartada (números sin respaldo: {missing})")
        return expression, None
    try:
        safe_calculate(new_expr)
    except ValueError as exc:
        run.step("auditor", {"expression": expression, "propuesta": new_expr},
                 f"corrección descartada (no calcula: {exc})")
        return expression, None
    run.step("auditor", {"expression": expression, "propuesta": new_expr},
             f"CORREGIDA: {review.get('reason', '')}")
    return new_expr, None


# --------------------------------------------------------------------------------------------
# Parte 1 (mejora del 30/11): controles de la FORMA de la fórmula según lo que pide la pregunta.
# Atacan errores de la Parte 1 que el prompt solo no corrige (Qwen ignora la regla):
#   - "percentage of X in Y" (sin change)    -> a / b * 100, nunca una resta   (dev_105)
#   - "average" (sin "percentage")           -> promedio, nunca * 100          (dev_077)
#   - "absolute percentage change"           -> resta simple, sin dividir       (dev_050)
#   - "change ... from/between AÑO1 and AÑO2" -> año más reciente menos el más viejo (dev_094)
# Se suman a los controles de la Parte 2 (mismo reintento único; si sigue mal, ABSTAIN).
# Validado: con la fórmula correcta de los 150 casos ningún control salta.
# --------------------------------------------------------------------------------------------
_YEAR_IN_CELL = re.compile(r"(?<!\d)(?:19|20)\d\d(?!\d)")
_CHANGE_WORDS = re.compile(r"\b(change|increase|decrease|growth|grew|declin\w*|variation)\b", re.I)


def _operand_year(value: float, table: list[list[str]]) -> int | None:
    """Año de la columna de donde sale un número: busca la celda y sube por la misma columna hasta
    la fila más cercana que tenga un año (sirve para sub-tablas con su propio encabezado)."""
    for i, row in enumerate(table):
        for j, cell in enumerate(row):
            pv = parse_number(cell)
            if pv is None or abs(pv - value) > 1e-9 or _YEAR_IN_CELL.fullmatch(str(cell).strip() or "x"):
                continue
            for k in range(i - 1, -1, -1):
                if j < len(table[k]):
                    ys = _YEAR_IN_CELL.findall(str(table[k][j]))
                    if len(ys) == 1:
                        return int(ys[0])
            return None
    return None


def formula_shape_problems(question: str, expression: str, table: list[list[str]]) -> list[str]:
    q = question or ""
    expr = clean_expression(expression)
    problems: list[str] = []
    is_change = bool(_CHANGE_WORDS.search(q))
    if re.search(r"\bpercentage of\b.+\b(in|of)\b", q, re.I) and not is_change and "-" in expr.lstrip("-"):
        problems.append("the question asks for the percentage that a part represents of a total: "
                        "use part / total * 100, not a subtraction")
    if re.search(r"\b(average|mean)\b", q, re.I) and not re.search(r"percent", q, re.I) and re.search(r"\*\s*100\b", expr):
        problems.append("the question asks for an average of the values: (v1 + v2 + ...) / n, without * 100")
    if re.search(r"\babsolute (percentage )?change\b", q, re.I) and "/" in expr:
        problems.append("'absolute change' of values that are already percentages is a plain subtraction "
                        "(later - earlier), without dividing")
    years = sorted(set(_YEAR_IN_CELL.findall(q)))
    m = re.fullmatch(r"\(?\s*(-?\d+(?:\.\d+)?)\s*-\s*\(?(-?\d+(?:\.\d+)?)\)?\s*\)?(\s*/.*)?", expr)
    if is_change and len(years) == 2 and m and not re.search(r"\bdifference between\b", q, re.I):
        y1, y2 = _operand_year(float(m.group(1)), table), _operand_year(float(m.group(2)), table)
        if y1 and y2 and y1 < y2:
            problems.append(f"the subtraction is inverted: {m.group(1)} is from {y1} and {m.group(2)} is from {y2}; "
                            "a change between years is later - earlier")
    problems += _total_column_problems(q, expr, table)
    return problems


def _cells_with_value(value: float, table: list[list[str]]) -> list[tuple[int, int]]:
    out = []
    for i, row in enumerate(table):
        for j, cell in enumerate(row[1:], start=1):
            pv = parse_number(cell)
            if pv is not None and abs(pv - value) < 1e-9:
                out.append((i, j))
    return out


def _total_column_problems(question: str, expr: str, table: list[list[str]]) -> list[str]:
    """'X as a percentage of the total ...' (dev_015): el total va de la MISMA columna que la parte.
    Si la parte sale de una columna y el divisor es la fila Total de otra columna, se pide el total
    de la columna de la parte."""
    if not re.search(r"\bpercentage of (the )?total\b", question, re.I):
        return []
    m = re.fullmatch(r"\(*\s*(-?\d+(?:\.\d+)?)\s*/\s*(-?\d+(?:\.\d+)?)\s*\)*\s*\*\s*100", expr)
    if not m:
        return []
    part_cells = _cells_with_value(float(m.group(1)), table)
    total_cells = [(i, j) for i, j in _cells_with_value(float(m.group(2)), table)
                   if str(table[i][0]).strip().lower().startswith("total")]
    if not part_cells or not total_cells or len(total_cells) != 1:
        return []
    ti, tj = total_cells[0]
    part_cols = {j for _, j in part_cells}
    if len(part_cols) > 1:
        # La parte aparece en varias columnas (p. ej. "Less than 1 year" y "Total"): se queda con la
        # columna cuyo encabezado nombra la pregunta.
        q_words = set(re.findall(r"[a-z0-9]+", question.lower().replace(" one ", " 1 ")))
        def score(j: int) -> int:
            head = " ".join(str(table[k][j]) for k in range(min(i for i, _ in part_cells)) if j < len(table[k]))
            return len({w for w in re.findall(r"[a-z0-9]+", head.lower()) if len(w) > 2 or w.isdigit()} & q_words)
        scores = {j: score(j) for j in part_cols}
        best = max(scores.values())
        winners = [j for j, s in scores.items() if s == best]
        if best == 0 or len(winners) != 1:
            return []
        part_cols = set(winners)
    if tj in part_cols:
        return []
    same = [table[ti][j] for j in sorted(part_cols) if j < len(table[ti]) and parse_number(table[ti][j]) is not None]
    if len(same) != 1:
        return []
    return [f"the total must come from the same column as the part ({m.group(1)}): use {parse_number(same[0]):g}, "
            f"not {m.group(2)}"]


_COST_ROW = re.compile(r"\b(expenses?|costs?|amorti[sz]ation|depreciation)\b", re.I)


def positive_average_of_costs(question: str, expr: str, table: list[list[str]]) -> str | None:
    """'average ... expenses' (dev_043): si todos los operandos son celdas entre paréntesis de una
    fila de gastos/costos, el promedio se informa positivo (como lo pide el dataset)."""
    if not re.search(r"\b(average|mean)\b", question, re.I) or not _COST_ROW.search(question):
        return None
    nums = [float(x) for x in re.findall(r"\d+(?:\.\d+)?", expr)]
    signed = re.findall(r"-\s*\(?\s*\d", expr)
    if len(nums) < 3 or len(signed) < len(nums) - 1:   # n operandos negativos + el divisor
        return None
    rows = set()
    for v in nums[:-1]:
        cells = [(i, j) for i, j in _cells_with_value(-v, table) if str(table[i][j]).strip().startswith("(")]
        if not cells:
            return None
        rows |= {i for i, _ in cells}
    if len(rows) != 1 or not _COST_ROW.search(str(table[rows.pop()][0])):
        return None
    return f"-({expr})"


def solve(case: CaseInput) -> CaseOutput:
    start = time.monotonic()
    run = _Run()

    # 1. Herramientas deterministas -----------------------------------------------------------
    table_view = inspect_table(case.table)
    run.step("inspect_table", {"rows": len(case.table)}, f"{len(table_view)} caracteres")
    notes_view = search_notes(case.paragraphs, case.question, top_k=6)
    run.step("search_notes", {"query": case.question, "top_k": 6}, notes_view[:300])
    scale_hint = detect_scale_hint(case.table, case.paragraphs, case.question)
    run.step("detect_scale_hint", {"question": case.question}, str(scale_hint))
    missing_years = missing_question_years(case.question, case.table)
    run.step("missing_question_years", {"question": case.question}, str(missing_years))

    # 2. LLM: veredicto + expresión ------------------------------------------------------------
    messages = [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": _user_prompt(case, table_view, notes_view, scale_hint, missing_years)},
    ]
    try:
        answer = run.ask(messages)
    except Exception as exc:
        return _abstain(case, run, f"error del LLM o JSON inválido ({type(exc).__name__}).")

    # Regla dura medida en dev_set: si falta un año de la pregunta en la tabla, no se responde.
    if missing_years:
        return _abstain(case, run, f"la tabla no contiene el/los año(s) {', '.join(missing_years)} que pide la pregunta.")

    if str(answer.get("verdict", "")).upper() != "SOLVED" or not answer.get("expression"):
        return _abstain(case, run, str(answer.get("reason") or "el modelo indicó evidencia insuficiente."))

    expression = str(answer["expression"])

    # 3. Guardrail de respaldo de operandos (con un reintento) --------------------------------
    grounded, missing = verify_operands_grounded_in_evidence(expression, case.table, case.paragraphs)
    run.step("verify_operands_grounded_in_evidence", {"expression": expression},
             "OK" if grounded else f"NO RESPALDADOS: {missing}")
    if not grounded and time.monotonic() - start < TIME_BUDGET_S / 2:
        messages += [
            {"role": "assistant", "content": json.dumps(answer, ensure_ascii=False)},
            {"role": "user", "content": (
                f"The numbers {missing} do not appear in the table or notes. Rewrite the expression using "
                "only literal numbers from the evidence, or answer ABSTAIN. Return the JSON again.")},
        ]
        try:
            answer = run.ask(messages)
        except Exception as exc:
            return _abstain(case, run, f"error del LLM en el reintento ({type(exc).__name__}).")
        if str(answer.get("verdict", "")).upper() != "SOLVED" or not answer.get("expression"):
            return _abstain(case, run, str(answer.get("reason") or "evidencia insuficiente tras el reintento."))
        expression = str(answer["expression"])
        grounded, missing = verify_operands_grounded_in_evidence(expression, case.table, case.paragraphs)
        run.step("verify_operands_grounded_in_evidence", {"expression": expression},
                 "OK" if grounded else f"NO RESPALDADOS: {missing}")
    if not grounded:
        return _abstain(case, run, f"operandos sin respaldo en la evidencia: {missing}.")

    # 3b. Auditor (LLM-as-judge): segunda llamada que revisa fila, año, cantidad, orden y fórmula --
    if AUDITOR_ENABLED and time.monotonic() - start < TIME_BUDGET_S / 2:
        expression, audit_abstain = _audit(case, run, table_view, notes_view, scale_hint, answer, expression)
        if audit_abstain:
            return _abstain(case, run, audit_abstain)

    # 3c. Controles de código (Parte 2, src/tools.review_answer): columna del año pedido, filas
    #     enumeradas en la pregunta y agregados con un solo número. Un reintento; si sigue mal, ABSTAIN.
    problems = (review_answer(case.question, expression, case.table, case.paragraphs)
                + formula_shape_problems(case.question, expression, case.table))
    run.step("review_answer", {"expression": expression}, "OK" if not problems else f"PROBLEMAS: {problems}")
    if problems and time.monotonic() - start < TIME_BUDGET_S / 2:
        messages += [
            {"role": "assistant", "content": json.dumps(answer, ensure_ascii=False)},
            {"role": "user", "content": (
                "Your expression has these problems: " + "; ".join(problems) + ". Fix the expression using "
                "only literal numbers from the evidence, or answer ABSTAIN. Return the JSON again.")},
        ]
        try:
            answer = run.ask(messages)
        except Exception as exc:
            return _abstain(case, run, f"error del LLM al corregir ({type(exc).__name__}).")
        if str(answer.get("verdict", "")).upper() != "SOLVED" or not answer.get("expression"):
            return _abstain(case, run, str(answer.get("reason") or "el modelo se abstuvo al corregir."))
        expression = str(answer["expression"])
        grounded, missing = verify_operands_grounded_in_evidence(expression, case.table, case.paragraphs)
        problems = (review_answer(case.question, expression, case.table, case.paragraphs)
                    + formula_shape_problems(case.question, expression, case.table))
        if not grounded:
            problems.append(f"operandos sin respaldo: {missing}")
        run.step("review_answer", {"expression": expression}, "OK" if not problems else f"PROBLEMAS: {problems}")
    if problems:
        return _abstain(case, run, f"la fórmula no pasa los controles de código: {'; '.join(problems)}"[:900])

    # 4. Cálculo determinista -----------------------------------------------------------------
    positive = positive_average_of_costs(case.question, clean_expression(expression), case.table)
    if positive:
        run.step("positive_average_of_costs", {"expression": expression}, positive)
        expression = positive
    try:
        value = safe_calculate(expression)
    except ValueError as exc:
        run.step("safe_calculate", {"expression": expression}, f"ERROR: {exc}")
        return _abstain(case, run, f"la expresión no se pudo calcular ({exc}).")
    run.step("safe_calculate", {"expression": expression}, f"{value}")

    # 5. Escala final y salida validada -------------------------------------------------------
    scale = scale_hint
    if scale != "percent" and _operands_are_percent_cells(expression, case):
        scale = "percent"
    scale = refine_scale_from_expression(scale, expression)  # Parte 2: razón × 100 -> percent

    return CaseOutput.model_validate({
        "case_id": case.case_id,
        "verdict": "SOLVED",
        "primary_value": value,
        "scale": scale,
        "derivation": clean_expression(expression),
        "execution_trace": [s.model_dump() for s in run.trace],
        "usage": run.usage().model_dump(),
    })


def safe_solve(case: CaseInput) -> CaseOutput:
    """Envoltorio final: nunca deja escapar una excepción (un 5xx cuesta -1.5)."""
    try:
        return solve(case)
    except Exception as exc:  # pragma: no cover - red de seguridad
        run = _Run()
        run.step("error_handler", {"case_id": case.case_id}, f"{type(exc).__name__}: {exc}")
        return _abstain(case, run, f"error interno ({type(exc).__name__}).")
