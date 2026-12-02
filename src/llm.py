"""
Cliente LLM del equipo (src/llm.py).

Un único punto de entrada, `chat_json(messages)`, que elige el proveedor según variables de entorno:

  - Track Colab / Open-Weight: RUNTIME_ENV=colab y LOCAL_MODEL_PATH=<ruta .gguf>
      -> llama-cpp-python en la GPU T4 (n_gpu_layers=-1). Lo exporta la Celda 3 del notebook.
  - Track Cloud (API): DEFAULT_MODEL=<proveedor/modelo> + la API key en .env
      -> LiteLLM. Ejemplos: gemini/gemini-3.1-flash-lite (GEMINI_API_KEY),
         openai/gpt-4.1-mini (OPENAI_API_KEY), anthropic/claude-haiku-4-5 (ANTHROPIC_API_KEY).
  - Pruebas sin modelo: set_mock(funcion) reemplaza al LLM (lo usa scripts/test_offline.py).

Siempre devuelve (texto, prompt_tokens, completion_tokens) para que el agente sume la telemetría.
"""

from __future__ import annotations

import os
import threading
import time
from collections import deque
from typing import Callable

try:
    from dotenv import load_dotenv

    load_dotenv()
except Exception:  # pragma: no cover - dotenv es opcional
    pass

Messages = list[dict[str, str]]
LLMResult = tuple[str, int, int]

_MOCK: Callable[[Messages], LLMResult] | None = None
_LOCAL_LLM = None
_LOCK = threading.Lock()
_CALL_TIMES: deque[float] = deque()


def set_mock(fn: Callable[[Messages], LLMResult] | None) -> None:
    """Reemplaza el LLM por una función (para pruebas offline). None vuelve al modelo real."""
    global _MOCK
    _MOCK = fn


def provider_name() -> str:
    if _MOCK is not None:
        return "mock"
    if os.getenv("LOCAL_MODEL_PATH") and os.getenv("RUNTIME_ENV", "local") == "colab":
        return f"local:{os.getenv('LOCAL_MODEL_NAME', os.path.basename(os.getenv('LOCAL_MODEL_PATH', '')))}"
    return os.getenv("DEFAULT_MODEL", "gemini/gemini-3.1-flash-lite")


# --------------------------------------------------------------------------------------------
# Proveedor local (Colab GPU T4)
# --------------------------------------------------------------------------------------------

def _get_local_llm():
    global _LOCAL_LLM
    if _LOCAL_LLM is None:
        from llama_cpp import Llama  # import diferido: no hace falta en el track Cloud

        _LOCAL_LLM = Llama(
            model_path=os.environ["LOCAL_MODEL_PATH"],
            n_gpu_layers=-1,
            n_ctx=int(os.getenv("N_CTX", "16384")),
            verbose=False,
        )
    return _LOCAL_LLM


def _chat_local(messages: Messages, max_tokens: int) -> LLMResult:
    llm = _get_local_llm()
    if "gemma" in os.getenv("LOCAL_MODEL_PATH", "").lower():  # Gemma no acepta el rol system
        system = "\n\n".join(m["content"] for m in messages if m["role"] == "system")
        rest = [m for m in messages if m["role"] != "system"]
        if rest and rest[0]["role"] == "user":
            rest[0] = {"role": "user", "content": f"{system}\n\n{rest[0]['content']}"}
        messages = rest
    out = llm.create_chat_completion(
        messages=messages,
        temperature=0.0,
        max_tokens=max_tokens,
        response_format={"type": "json_object"},
    )
    usage = out.get("usage") or {}
    return (
        out["choices"][0]["message"]["content"] or "",
        int(usage.get("prompt_tokens", 0)),
        int(usage.get("completion_tokens", 0)),
    )


# --------------------------------------------------------------------------------------------
# Proveedor Cloud (LiteLLM)
# --------------------------------------------------------------------------------------------

def _respect_rpm() -> None:
    """Respeta RPM_LIMIT (llamadas por minuto), útil con el plan gratuito de Gemini."""
    limit = int(os.getenv("RPM_LIMIT", "0") or 0)
    if limit <= 0:
        return
    now = time.monotonic()
    while _CALL_TIMES and now - _CALL_TIMES[0] > 60:
        _CALL_TIMES.popleft()
    if len(_CALL_TIMES) >= limit:
        time.sleep(max(0.0, 60 - (now - _CALL_TIMES[0])) + 0.1)
    _CALL_TIMES.append(time.monotonic())


def _chat_cloud(messages: Messages, max_tokens: int) -> LLMResult:
    import litellm  # import diferido: no hace falta en el track Colab

    model = os.getenv("DEFAULT_MODEL", "gemini/gemini-3.1-flash-lite")
    last_error: Exception | None = None
    for attempt in range(3):
        _respect_rpm()
        try:
            resp = litellm.completion(
                model=model,
                messages=messages,
                temperature=0.0,
                max_tokens=max_tokens,
                response_format={"type": "json_object"},
                timeout=float(os.getenv("LLM_TIMEOUT", "40")),
            )
            usage = getattr(resp, "usage", None)
            return (
                resp.choices[0].message.content or "",
                int(getattr(usage, "prompt_tokens", 0) or 0),
                int(getattr(usage, "completion_tokens", 0) or 0),
            )
        except Exception as exc:  # rate limit o error transitorio: reintento corto
            last_error = exc
            time.sleep(2 * (attempt + 1))
    raise RuntimeError(f"Fallo del LLM ({model}): {last_error}")


# --------------------------------------------------------------------------------------------
# API pública
# --------------------------------------------------------------------------------------------

def chat_json(messages: Messages, max_tokens: int = 600) -> LLMResult:
    """Envía los mensajes y devuelve (texto_json, prompt_tokens, completion_tokens)."""
    if _MOCK is not None:
        return _MOCK(messages)
    if provider_name().startswith("local:"):
        with _LOCK:  # una sola GPU: llamadas en serie
            return _chat_local(messages, max_tokens)
    return _chat_cloud(messages, max_tokens)
