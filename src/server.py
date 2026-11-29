"""
Plantilla Oficial de Microservicio Caja Negra (src/server.py).
Expone el contrato estándar exigido por el Evaluador Remoto Cloud:
  - GET  /health -> Verificación de disponibilidad de pre-vuelo (sin descontar cuota).
  - POST /solve  -> Recibe `CaseInput` y retorna `CaseOutput` validado con Pydantic.

Los equipos deben conectar su propio pipeline o agente dentro de `solve_endpoint`.
"""

from __future__ import annotations

import os
from typing import Any

from fastapi import FastAPI

try:
    from .schemas import CaseInput, CaseOutput, TokenUsage, Verdict
    from .agent import safe_solve
    from .llm import provider_name
except ImportError:
    from schemas import CaseInput, CaseOutput, TokenUsage, Verdict
    from agent import safe_solve
    from llm import provider_name

RUNTIME_ENV = os.getenv("RUNTIME_ENV", "local")

app = FastAPI(
    title="UTN FRSR - Agentic Financial RAG Black-Box Endpoint",
    version="3.0.0",
    description="Contrato estándar POST /solve para el Benchmark Challenge sobre formularios 10-K.",
)


@app.get("/health")
def healthcheck() -> dict[str, Any]:
    """Verificación de pre-vuelo invocada por el Evaluador Remoto antes de cada corrida."""
    return {
        "status": "ok",
        "service": "starter-kit-blackbox-endpoint",
        "runtime": RUNTIME_ENV,
        "model": provider_name(),
    }


@app.post("/solve", response_model=CaseOutput)
def solve_endpoint(case_input: CaseInput) -> CaseOutput:
    """
    Punto de entrada principal del desafío: delega en el agente del equipo (src/agent.py).
    `safe_solve` nunca lanza excepciones: ante un error devuelve ABSTAIN (0 puntos) en lugar
    de un HTTP 500 (-1.5 puntos).
    """
    return CaseOutput.model_validate(safe_solve(case_input).model_dump())


if __name__ == "__main__":
    import uvicorn

    port = int(os.getenv("PORT", "8000"))
    uvicorn.run(app, host="0.0.0.0", port=port)
