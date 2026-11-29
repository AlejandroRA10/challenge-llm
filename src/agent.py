"""
Agente del equipo (src/agent.py) — Nivel 1 con guardrails y un reintento.

Flujo de `solve(case_input)`:
  1. Herramientas deterministas: inspect_table, search_notes, detect_scale_hint y la regla de
     años faltantes (missing_question_years).
  2. Una llamada al LLM que devuelve JSON: veredicto + expresión aritmética con números literales.
  3. Guardrail: cada número de la expresión tiene que existir en la tabla o en las notas.
     Si no, se le devuelve el error al LLM UNA vez para que corrija o se abstenga.
  4. safe_calculate hace la cuenta (el LLM nunca calcula).
  5. Se arma y valida el CaseOutput. Ante cualquier duda o error: ABSTAIN (0 puntos, nunca -1).
"""

from __future__ import annotations

import json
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
        safe_calculate,
        search_notes,
        verify_operands_grounded_in_evidence,
    )

TIME_BUDGET_S = 75  # el evaluador corta a los 90 s por caso

SYSTEM_PROMPT = """You are a meticulous financial analyst answering a question about a 10-K style table and its notes.
You NEVER do arithmetic yourself: you write an arithmetic expression that a calculator will execute.

Rules:
- Use ONLY numbers that appear literally in the TABLE or NOTES. Write them without thousands separators (1,234.5 -> 1234.5). A value shown as (123) in the table is negative: write -123.
- Read the [Alineación columna=valor por fila] block to pick the right row AND the right column (year).
- "change" / "difference" / "increase" between years = later value - earlier value. Unless the question names the order explicitly.
- "percentage change" / "% change" / "growth rate" = (later - earlier) / earlier * 100.
- "as a percentage of" / "proportion" expressed as percent = part / total * 100.
- "average" of N values = (v1 + ... + vN) / N.
- Keep the table's own units: do NOT convert thousands/millions; the calculator handles the scale.
- If ANY value needed is missing from the evidence (for example the requested year column does not exist), answer ABSTAIN. Guessing is penalized much more than abstaining.

Reply with a single JSON object and nothing else:
{"verdict": "SOLVED" or "ABSTAIN",
 "operands": [{"label": "row / column it comes from", "value": "number as used"}],
 "expression": "arithmetic expression using only those numbers, or empty if ABSTAIN",
 "reason": "one short sentence"}"""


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
        text, p, c = llm.chat_json(messages)
        self.prompt_tokens += p
        self.completion_tokens += c
        self.llm_calls += 1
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

    # 4. Cálculo determinista -----------------------------------------------------------------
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
