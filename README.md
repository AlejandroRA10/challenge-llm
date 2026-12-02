# challenge-llm — Equipo

Repositorio del equipo para el **Challenge integrador** de *Desarrollo de Aplicaciones con LLMs y Modelos Generativos* (UTN FRSR). Parte del Starter Kit oficial de la cátedra (más abajo, sin cambios) y agrega nuestro agente.

## Estado actual

| Prueba | Puntaje |
| --- | --- |
| Sin modelo (oráculo), 150 casos | **+131 de 135** (era +129; el techo subió con los controles de la parte 2) |
| Qwen 2.5 7B en Colab T4, 150 casos — agente v1 (23/11) | +82 de 135 (108 correctas, ~7,5 s por caso) |
| Qwen 2.5 7B en Colab T4, 150 casos — v1 + reglas del prompt (29/11) | **+95 de 135** (115 correctas, 0 errores de formato, 0 tiempos agotados, 8,4–10,4 s por caso en dos corridas). Auditor: medido, no mejora (+90), queda apagado |
| Qwen 2.5 7B en Colab T4, 150 casos — partes 1 + 2 mergeadas (30/11) | **+101 de 135** |
| Qwen 2.5 7B en Colab T4, 150 casos — + control de forma de la fórmula | **+108 de 135** (119 correctas, 20 abstenciones —14 irresolubles + 6 prudentes—, 11 errores, 0 tiempos agotados, 8,8 s por caso) |
| **API Gemini 3.1 Flash Lite (Colab + túnel), 150 casos — partes 1 + 2** | **+115 de 135** (85%; 128 casos en la 1ª corrida y los 22 restantes en una 2ª, porque el server local se cayó a mitad de la 1ª: los 22 se corrieron de nuevo sin errores). Medido sobre `main` 24c09bd. Latencia avg 13,0 s · p50 6,3 s · p95 51,6 s · máx 63,1 s · 0 errores de formato |
| **Calibración ciega en la plataforma (30 casos, 30/11)** | **+20.00 de 27** (49.862 tokens, 11,1 s por caso, 0 errores de esquema, 0 errores HTTP) |

### Ramas del equipo

| Rama | Qué aporta | PR |
| --- | --- | --- |
| `parte1-auditor` | **Parte 1** (reglas del prompt: +82 → +95) y **parte 2** (controles de código: +95 → +101), con el oráculo en +131 | mergeada en `main` (24c09bd) |
| `parte1-mejoras` | Control de forma de la fórmula según la pregunta (+101 → +108 con Qwen) | #3, mergeada en `main` |
| `parte3-infra` | **Parte 3**: notebook de Colab con modo API, guía de la plataforma y resultados | #4, mergeada en `main` |
| `fix-telemetria` | La llamada al LLM se cuenta aunque falle (anomalías de telemetría de la calibración #3) | #5, mergeada en `main` |

### Qué hizo cada uno

| Integrante | Parte | Qué aportó (según commits y PRs) |
| --- | --- | --- |
| **Carolina Bravo** | Base del agente + Parte 1 — prompt, auditor y controles de forma | **Base del equipo:** Starter Kit integrado y agente v1 completo (herramientas de `src/tools.py`, flujo de `src/agent.py`, conexión con el modelo en `src/llm.py`, servidor y `scripts/test_offline.py`): +82 con Qwen, +129 sin modelo. **Parte 1:** reglas del prompt (+82 → +95 con Qwen, 2 corridas), auditor LLM-as-judge medido (+76 original, +90 arreglado: queda apagado), análisis de los 150 casos, `formula_shape_problems` en `src/agent.py` (+101 → +108, PR #3) y conteo de la llamada al LLM aunque falle (anomalías de telemetría de la calibración #3, PR #5) |
| **Alejandro Ruiz** | Parte 2 — controles de código | `review_answer` en `src/tools.py` (columna del año, filas enumeradas, agregados con un solo número, escala en millones): +95 → +101 con Qwen, oráculo +129 → +131 (PR #2) |
| **Sol Parada** | Parte 3 — Colab y plataforma | Registro del equipo en la plataforma, notebook `Challenge_Parte3_Colab_Plataforma.ipynb` con modo API, comparación de 8 modelos Gemini, calibración ciega #3 (+20 de 27) y diagnóstico de la anomalía de telemetría (PR #4) |

Detalle de los errores y mejoras propuestas: [`RESULTADOS_PRUEBA.md`](RESULTADOS_PRUEBA.md). Cómo está armado y cómo correrlo: [`EQUIPO.md`](EQUIPO.md).

## Qué es nuestro

| Archivo | Qué hace |
| --- | --- |
| `src/tools.py` | Herramientas deterministas: tabla alineada, búsqueda en notas, escala, calculadora segura, controles de evidencia |
| `src/llm.py` | Conexión con el modelo: local en Colab (llama-cpp) o API vía LiteLLM |
| `src/agent.py` | El agente: evidencia → fórmula del modelo → controles → cálculo → respuesta (o ABSTAIN) |
| `src/server.py` | `POST /solve` del kit, conectado al agente |
| `scripts/test_offline.py` | Prueba de los 150 casos sin modelo |
| `notebooks/Challenge_Parte3_Colab_Plataforma.ipynb` | Notebook de Colab del equipo: repo propio, **modo API** (Gemini por Secrets), evaluación y túnel (Parte 3) |

No se modifican `src/schemas.py`, `src/evaluator.py` ni `data/dev_set.json`.

## Reglas para trabajar en equipo

1. Cada integrante trabaja en **su rama** y toca **sus archivos**.
2. Antes de unir una rama a `main`: `python scripts/test_offline.py` tiene que seguir dando **+131**
   (el piso era +129 hasta que la parte 2 mergeó los controles de `src/tools.py`).
3. Nunca subir `.env` ni claves de API.

---

## Parte 3 — Colab y plataforma

Infraestructura: dejar el agente ejecutándose en la GPU T4 de Google Colab, exponerlo por túnel
público y correr las calibraciones contra el Evaluador Remoto.

### Notebook de Colab

`notebooks/Challenge_Parte3_Colab_Plataforma.ipynb` es el template oficial con el repositorio del
equipo y un **modo API** agregado. Se sube a Colab (*File → Upload notebook*) y se ejecuta celda por
celda:

| Celda | Qué hace | ¿Hace falta? |
| :--- | :--- | :--- |
| 1 | Clona/actualiza el repo del equipo, instala `requirements.txt`, descarga `cloudflared` | siempre |
| 2 | Instala `llama-cpp-python` con CUDA 12 | **solo Open-Weight** (modelo GGUF local) |
| 3 | Descarga el modelo GGUF (Qwen 2.5 7B Q4_K_M) | **solo Open-Weight** (modelo GGUF local) |
| **2b** | **Modo API**: lee `GEMINI_API_KEY` de Colab Secrets y fija `DEFAULT_MODEL` | **solo Cloud (API)** |
| 4 | `sync_repo()`, `RUNTIME_ENV=colab`, recarga `src/` y levanta FastAPI; verifica `GET /health` | siempre |
| 5 | Evaluación local contra `data/dev_set.json` (`LIMIT`, `VERBOSE`) | siempre |
| 6 | Abre (o renueva) el túnel público de Cloudflare | siempre |

En **modo API** se saltan las celdas 2 y 3 y **no hace falta GPU T4** (alcanza con el runtime CPU):
el modelo corre en la API de Google y el notebook solo levanta el servidor y el túnel. La celda 2b
también borra `LOCAL_MODEL_PATH`, para que una sesión anterior con el GGUF cargado no se cuelgue.

> **En Colab no se desarrolla** (`AGENTS.md` §3.1): el código se edita en el PC, se sube a GitHub y
> Colab lo baja con `git pull` (celda 4). La celda 2b no es "desarrollar": configura el runtime, que
> es lo que recomienda `docs/GUIA_TRACK_COLAB.md` (línea 132) para correr con API desde Colab.

### Modelo: cuál usar y por qué

Medimos 8 modelos con el agente real sobre `data/dev_set.json` (20 casos cada uno):

| `DEFAULT_MODEL` | Resultado | Motivo |
| :--- | :--- | :--- |
| **`gemini/gemini-3.1-flash-lite`** | **+16 / +18** | el que usamos: responde JSON limpio y rápido |
| `gemini/gemini-3.6-flash` | +11 / +18 | necesita `LITELLM_DROP_PARAMS=true` (rechaza `temperature`) |
| `gemini/gemini-3.5-flash` | +3 / +18 | se pasa del timeout de 40 s |
| `gemini/gemini-3-flash-preview` | +1 / +18 | corta la respuesta a mitad de JSON |
| `gemini/gemini-2.5-flash` | **404** | ya no existe para las claves actuales (¡no es el default!) |
| `gemini-3.7-flash`, `3.8-flash`, `3.1-flash`, `flash-latest` | 0 / +18 | el modelo "piensa" y se come los 600 tokens de `max_tokens`: la respuesta llega truncada y `_parse_json` falla |
| `gemini-4-argon`, `4-carbon` | 429 | el plan gratis no da cuota para la serie 4 |
| `gemini-4-hydrogen` | 503 | "high demand" |

Motivo de fondo: `src/llm.py` manda siempre `temperature=0.0` y `max_tokens=600`. Los Gemini 3.6+
rechazan `temperature` (`UnsupportedParamsError`) y los que "piensan" agotan el presupuesto antes de
devolver el JSON. `gemini-3.1-flash-lite` es el más estable para el track API.

### Variables de entorno

| Variable | Dónde se define | Valor |
| :--- | :--- | :--- |
| `GEMINI_API_KEY` | Colab **Secrets** (celda 2b) / `.env` local | clave de Google AI Studio. **Nunca en GitHub** |
| `DEFAULT_MODEL` | celda 2b / `.env` | `gemini/gemini-3.1-flash-lite` |
| `RPM_LIMIT` | celda 2b / `.env` | `10` (límite del plan gratis de Gemini) |
| `AUDITOR` | opcional | `1` enciende el auditor de la parte 1 (por defecto `0`: medido, no mejora) |
| `LLM_TIMEOUT` | opcional | timeout de cada llamada al LLM en segundos (por defecto `40`). Un caso que pase los 90 s puntúa `0.0` (no `-1.5`): el agente nunca devuelve un esquema inválido |

### Plataforma de evaluación

- **URL**: <http://35.254.103.29/> · **Código de invitación**: `UTN-AIENG-2026-DYT7`
- **Equipo**: `Grupo 1 - UTN FRSR` · **team_id**: `grupo-1-utn-frsr-deae` · **API Key**: `utn_...`
  (se muestra **una sola vez** al registrar → guardarla fuera del repo y compartirla por chat
  privado. **No volver a registrar**: el código de invitación es de un solo uso y cada email puede
  pertenecer a un solo equipo).

| Corrida | Track | Puntaje | Tokens | Latencia |
| :--- | :--- | :--- | :--- | :--- |
| #3 (30 casos ciegos) | Colab Open-Weight | **+20.00 / +27** | 49.862 | 11,1 s por caso |

**Cómo se corre una calibración**

1. Celda 6 → copiar la URL `https://xxxx.trycloudflare.com` y verificar `<URL>/health` en el navegador.
2. Plataforma → **Ingresar** (email de un integrante + API Key `utn_...`) → **Mi Equipo** → pegá la
   URL **base** (sin `/solve` y sin `/health`) → **🧪 Ejecutar Calibración (30 casos)**.
3. Entre corridas hay un **cooldown de 600 s**. Si se cae el túnel, la corrida queda `interrupted`
   **sin penalización**: se renueva el túnel y se usa **▶️ Reanudar** (2 reanudaciones por corrida).
4. Quedan **9 de 10** calibraciones: gastarlas solo cuando haya un cambio real medido.

**Diagnóstico de la corrida #3 → qué corregir y en qué archivo**

| Hallazgo | Dónde se arregla |
| :--- | :--- |
| 2 casos con anomalía de telemetría | `src/agent.py` / `src/llm.py` (parte 1) |
| 5 casos de abstención cautelosa (se dejaron puntos sobre la mesa) | `src/tools.py` (parte 2) |
| 1 caso con `scale` incorrecto | `src/tools.py` (parte 2) |

**Causa de la anomalía de telemetría** (reproducida en local: 1 de cada 22 casos): cuando la llamada
al LLM falla (timeout o error de red), `llm.chat_json` lanza excepción y `run.ask()` no llega a
contar la llamada → el agente se abstiene con `usage = {prompt_tokens: 0, completion_tokens: 0,
llm_calls: 0}` y el evaluador lo marca como anomalía (`total_tokens < 50 or llm_calls < 1`).
No afecta el puntaje del caso (abstención = 0 puntos) pero ensucia el diagnóstico.

### Seguridad (regla del equipo)

- Las claves viven en **Colab Secrets** (celda 2b) o en el **`.env` local**, que está en `.gitignore`.
- **Nunca** commitear `.env`, `GEMINI_API_KEY`, `OPENAI_API_KEY` ni la API Key `utn_...` de la plataforma.
- Para compartir la API Key del equipo: por chat privado, nunca por el repo.

### Verificación antes de subir cambios

```bash
python scripts/test_offline.py     # debe dar +131
```

---

# 🏆 Agent-Based Financial QA Challenge (UTN FRSR)

Repositorio oficial del **Desafío Competitivo Integrador** de la materia electiva **Desarrollo de Aplicaciones con LLMs y Modelos Generativos** (Universidad Tecnológica Nacional · Facultad Regional San Rafael).

---

## 🎯 Misión del Desafío

Construir un sistema de **Agent-Based Financial QA** expuesto como microservicio HTTP (`POST /solve`) capaz de responder consultas cuantitativas sobre reportes financieros híbridos (**Formularios 10-K / TAT-QA**), combinando tablas contables y notas narrativas, delegando el cálculo exacto a herramientas deterministas y absteniéndose (`ABSTAIN`) cuando falte evidencia indispensable.

---

## 📦 Estructura y Contenido del Kit Inicial

```text
aieng-utn-rag-challenge/
├── data/
│   └── dev_set.json                   # Dataset Público de Desarrollo (150 casos)
├── docs/
│   ├── assets/                        # Capturas reales de la plataforma y el visualizador
│   ├── GUIA_DIDACTICA.md              # Guía de buenas prácticas, tools, RAG y referencia
│   ├── guia_didactica.html            # Presentación interactiva con notas de estudio
│   ├── guia_plataforma.html           # Manual paso a paso de la Plataforma Cloud (con capturas)
│   └── guia_viewer.html               # Manual paso a paso del Visualizador local (con capturas)
├── notebooks/
│   └── Colab_Starter_Template.ipynb   # Plantilla para Google Colab + cloudflared
├── scripts/
│   ├── run_local_eval.py              # Cliente HTTP para evaluación local
│   ├── start_tunnel.py                # Túnel Cloudflare hacia localhost (CLI y Colab)
│   ├── viewer.py                      # Visualizador web de casos y predicciones
│   └── viewer_ui/                     # Interfaz web estática (HTML/CSS/JS)
├── src/
│   ├── __init__.py
│   ├── schemas.py                     # Contrato formal Pydantic v2
│   ├── evaluator.py                   # Arnés de evaluación local offline
│   └── server.py                      # Plantilla base FastAPI (GET /health, POST /solve)
├── AGENTS.md                          # Guía operativa para desarrolladores y agentes
├── ARCHITECTURE.md                    # Mapa técnico y flujo de evaluación local/remota
├── README.md
└── requirements.txt
```

* **`src/schemas.py`**: Contrato formal Pydantic v2 (`CaseInput`, `CaseOutput`, `ExecutionStep`, `TokenUsage`).
* **`src/evaluator.py`**: Arnés de evaluación local offline (idéntico al motor del servidor central).
* **`src/server.py`**: Plantilla base del microservicio FastAPI (`GET /health` y `POST /solve`).
* **`scripts/run_local_eval.py`**: Cliente HTTP que envía `data/dev_set.json` a tu `POST /solve` local y ejecuta `src/evaluator.py`.
* **`scripts/start_tunnel.py`**: CLI recomendado (Terminal 3) para exponer tu servidor local vía Cloudflare Tunnel verificando `GET /health` previo (alternativas: `cloudflared` manual o dominio HTTPS propio); además exporta `start_tunnel()` reutilizado en Colab.
* **`scripts/viewer.py`**: Visualizador web local para recorrer los 150 casos de `data/dev_set.json` y contrastar `predictions_local.json` contra el *Ground Truth*.
* **`data/dev_set.json`**: Dataset Público de Desarrollo (**150 casos**: 135 resolubles `SOLVED` + 15 incompletos `ABSTAIN`).
* **`notebooks/Colab_Starter_Template.ipynb`**: Plantilla en 6 celdas para el **Track Open-Weight** en Google Colab GPU T4: clona/actualiza el **repositorio propio de tu equipo** (`REPO_URL`, público o privado con `GITHUB_TOKEN`), define `sync_repo()` y descarga `cloudflared` (Celda 1), instala `llama-cpp-python` con CUDA 12 (Celda 2), descarga el modelo GGUF y exporta `LOCAL_MODEL_PATH` (Celda 3), hace `pull`, fija `RUNTIME_ENV=colab` y levanta `src/server.py` en hilo daemon (Celda 4), ejecuta la evaluación local configurable (Celda 5) y abre/renueva el túnel vía `scripts/start_tunnel.py` (Celda 6).

---

## 🚀 Inicio Rápido

```bash
# 1. Clonar (o hacer fork hacia el repo propio de tu equipo) e instalar dependencias
git clone https://github.com/chebaperez/aieng-utn-rag-challenge.git
cd aieng-utn-rag-challenge
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt

# 2. Levantar el servidor de caja negra (Terminal 1)
uvicorn src.server:app --host 0.0.0.0 --port 8000

# 3. Evaluar tu servidor HTTP localmente contra data/dev_set.json (Terminal 2)
python scripts/run_local_eval.py --limit 20 --verbose

# 4. Explorar visualmente los 150 casos y contrastar predicciones vs Ground Truth
python scripts/viewer.py --open

# 5. Exponer el servidor al Evaluador Remoto vía Cloudflare Tunnel (Terminal 3, recomendado)
python scripts/start_tunnel.py
# Alternativas: `cloudflared tunnel --url http://127.0.0.1:8000` manual o un dominio HTTPS propio.
```

> **💡 Flujo de trabajo en Track Open-Weight (Colab):** cada equipo debe trabajar sobre **su propio repositorio en GitHub** (fork o copia del Starter Kit, público/accesible por HTTPS para Colab). **En Colab no se desarrolla**: desarrollá en tu PC local, hacé `push` a la rama principal de tu repositorio y usá `notebooks/Colab_Starter_Template.ipynb` únicamente para clonar/hacer `pull` y ejecutar en GPU T4.

---

## 🔌 Ejemplo del Contrato JSON (`POST /solve`)

### Entrada (`CaseInput`)
```json
{
  "case_id": "dev_001",
  "question": "What was the percentage change in total emissions?",
  "table": [
    ["", "2019", "2018"],
    ["Total emissions", "4,785.7", "5,087.6"]
  ],
  "paragraphs": [
    {"index": 1, "text": "Greenhouse gas emissions (Tonnes of CO2e)."}
  ]
}
```

### Salida (`CaseOutput`)
```json
{
  "case_id": "dev_001",
  "verdict": "SOLVED",
  "primary_value": -5.934,
  "scale": "percent",
  "derivation": "(4785.7 - 5087.6) / 5087.6 * 100",
  "execution_trace": [
    {
      "step_index": 1,
      "tool_name": "safe_calculate",
      "tool_input": {"expression": "(4785.7 - 5087.6) / 5087.6 * 100"},
      "tool_output": "-5.934036"
    }
  ],
  "usage": {
    "prompt_tokens": 350,
    "completion_tokens": 80,
    "total_tokens": 430,
    "llm_calls": 1
  }
}
```

---

## ⚖️ Reglas de Evaluación y Puntuación

1. **Contrato Estricto (`CaseOutput`):**
   - `verdict`: `"SOLVED"` o `"ABSTAIN"`.
   - `primary_value`: `float` finito obligatorio si `verdict == "SOLVED"`; `null` si `verdict == "ABSTAIN"`.
   - `scale`: `null`, `"thousand"`, `"million"`, `"billion"` o `"percent"`. Cuando `scale == "percent"`, el valor debe expresarse en puntos porcentuales de 0 a 100 (ej. `15.4` para `15.4%`, nunca `0.154`).
   - `execution_trace`: Al menos 1 paso de herramienta registrado cuando `verdict == "SOLVED"`.
   - `usage`: `total_tokens` debe ser exactamente igual a `prompt_tokens + completion_tokens`.
2. **Normalización y Tolerancia:**
   - Las magnitudes (`thousand`, `million`, `billion`, `null`) se normalizan al marco de escala del *Ground Truth* y se aprueban si `abs_err <= 0.01` o `rel_err <= 0.001`.
   - `"percent"` solo es compatible con `"percent"`.
3. **Función de Puntuación Asimétrica:**
   - **`+1.0` punto:** `SOLVED` correcto dentro de tolerancia.
   - **` 0.0` puntos:** `ABSTAIN` declarado o `TIMEOUT` (`>90s` en el endpoint).
   - **`-1.0` punto:** `SOLVED` erróneo, escala incompatible o alucinación sobre un caso `ABSTAIN`.
   - **`-1.5` puntos:** Violación del esquema `CaseOutput` o error HTTP 5xx/conexión.
4. **Criterio de Desempate en Leaderboard:**
   1. Mayor Puntaje Neto acumulado.
   2. Menor consumo total de tokens (`total_tokens`).
   3. Menor latencia promedio por caso.

---

## 📚 Documentación Complementaria

* [**Presentación Interactiva (`docs/guia_didactica.html`)**](./docs/guia_didactica.html): Versión web interactiva (abrir en el navegador) con diagramas clicables, simuladores de escala/puntaje y panel sincronizado de notas de estudio (`N`).
* [**Guía del Visualizador Local (`docs/guia_viewer.html`)**](./docs/guia_viewer.html): Manual paso a paso con capturas reales de `scripts/viewer.py` para explorar `data/dev_set.json`, cargar `predictions_local.json`, filtrar errores (`WRONG_VALUE`, `SCALE_MISMATCH`, `HALLUCINATION_ON_ABSTAIN`, `ABSTAIN_CAUTIOUS`, `SCHEMA_ERROR`) y auditar `Execution Trace` y telemetría.
* [**Guía de la Plataforma de Evaluación Cloud (`docs/guia_plataforma.html`)**](./docs/guia_plataforma.html): Manual paso a paso con capturas reales desde el registro del equipo y generación de la `API Key`, hasta las corridas de Calibración (30 casos), el Diagnóstico Ciego, la recuperación ante caídas de túnel (`Reanudar`) y la Evaluación Final (100 casos).
* [**Guía Didáctica y de Buenas Prácticas (`docs/GUIA_DIDACTICA.md`)**](./docs/GUIA_DIDACTICA.md): Catálogo conceptual de tools recomendadas, estrategia efectiva de RAG (*Retrieval Adaptativo* vs. *Pattern RAG*), progresión didáctica de referencia en 3 niveles con resultados medidos, patrones de falla y uso del Evaluador Remoto.
* [**Arquitectura del Starter Kit (`ARCHITECTURE.md`)**](./ARCHITECTURE.md): Mapa de componentes, contrato HTTP de caja negra, flujo de evaluación local/remota y topologías por Track.
* [**Guía Operativa para Agentes y Desarrolladores (`AGENTS.md`)**](./AGENTS.md): Invariantes del contrato, flujo de verificación offline y checklist de diagnóstico.

