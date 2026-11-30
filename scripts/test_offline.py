"""
Prueba offline del pipeline SIN modelo real (scripts/test_offline.py).

Reemplaza el LLM por un "oráculo" que contesta lo que contestaría un modelo perfecto
(la fórmula del ground truth, o ABSTAIN), y pasa los 150 casos de data/dev_set.json por el
servidor HTTP real (FastAPI TestClient) y por el evaluador oficial.

Sirve para verificar todo lo que NO es el modelo: herramientas, guardrails, escala, regla de
años faltantes, formato del contrato y telemetría. Si acá algo da mal, el error es nuestro,
no del LLM.

Uso:  python scripts/test_offline.py            (oráculo perfecto)
      python scripts/test_offline.py --naive    (oráculo que nunca se abstiene: mide los guardrails)
      python scripts/test_offline.py --replay resultados/casos150_b8303c1.csv
            (repite la fórmula que dio Qwen en una corrida real: mide los controles de código
             contra los errores reales del modelo sin GPU. Si un control pide reintento, el
             "modelo" repite la misma fórmula, así que el resultado es un piso: con Qwen real
             el reintento puede convertir algunas abstenciones en aciertos)
"""

from __future__ import annotations

import argparse
import csv
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from fastapi.testclient import TestClient  # noqa: E402

from src import llm  # noqa: E402
from src.evaluator import evaluate_dataset, load_dataset  # noqa: E402
from src.server import app  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--naive", action="store_true",
                        help="el oráculo responde SOLVED siempre (inventa en los casos ABSTAIN)")
    parser.add_argument("--replay", metavar="CSV",
                        help="CSV de una corrida real (columna formula_nuestra) para repetir sus fórmulas")
    parser.add_argument("--verbose", action="store_true", help="lista también los casos correctos con controles")
    args = parser.parse_args()

    dataset = load_dataset(ROOT / "data" / "dev_set.json")
    by_question = {c.question: c for c in dataset}
    replay = {}
    if args.replay:
        with open(ROOT / args.replay, encoding="utf-8") as fh:
            replay = {r["case_id"]: r["formula_nuestra"] for r in csv.DictReader(fh)}

    def oracle(messages):
        user = next(m["content"] for m in messages if m["role"] == "user")
        question = re.search(r"QUESTION: (.*)", user).group(1).strip()
        case = by_question[question]
        gt = case.ground_truth
        if replay:
            formula = replay.get(case.case_id, "").strip()
            if not formula or formula.upper().startswith("ABSTAIN"):
                answer = {"verdict": "ABSTAIN", "operands": [], "expression": "", "reason": "replay"}
            else:
                answer = {"verdict": "SOLVED", "operands": [], "expression": formula, "reason": "replay"}
        elif gt.verdict.value == "ABSTAIN" and not args.naive:
            answer = {"verdict": "ABSTAIN", "operands": [], "expression": "", "reason": "falta evidencia"}
        elif gt.verdict.value == "ABSTAIN":
            answer = {"verdict": "SOLVED", "operands": [], "expression": "1234.5 - 1000.25", "reason": "inventado"}
        else:
            answer = {"verdict": "SOLVED", "operands": [], "expression": gt.derivation, "reason": "oráculo"}
        text = json.dumps(answer)
        return text, max(60, len(user) // 4), max(20, len(text) // 4)

    llm.set_mock(oracle)
    client = TestClient(app)
    assert client.get("/health").json()["status"] == "ok"

    predictions = []
    http_errors = 0
    for case in dataset:
        resp = client.post("/solve", json=case.to_case_input().model_dump())
        if resp.status_code != 200:
            http_errors += 1
            continue
        predictions.append(resp.json())

    summary = evaluate_dataset(dataset, predictions)
    data = summary.model_dump()
    keys = ["net_score", "max_possible_score", "accuracy_rate", "telemetry_anomaly_count"]
    print({k: data.get(k) for k in keys if k in data})
    print("verdict_breakdown:", data.get("verdict_breakdown"))
    print("errores HTTP:", http_errors)
    for r in data.get("results", []):
        if r["status"] not in ("CORRECT", "ABSTAIN_ON_UNSOLVABLE"):
            print(f"  {r['case_id']}: {r['status']} — {r.get('detail', '')[:140]}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
