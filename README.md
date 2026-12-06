# challenge-llm — Equipo

Repositorio del equipo para el **Challenge integrador** de *Desarrollo de Aplicaciones con LLMs y Modelos Generativos* (UTN FRSR). Parte del Starter Kit oficial de la cátedra (más abajo, sin cambios) y agrega nuestro agente.

## Estado actual

| Prueba | Puntaje |
| --- | --- |
| Sin modelo (oráculo), 150 casos | **+134 de 135** (era +129; +131 con la parte 2 y +134 con el ajuste del 06/12: año por saldo inicial, filas con la misma fecha y escala de razón × 100) |
| Qwen 2.5 7B en Colab T4, 150 casos — agente v1 (23/11) | +82 de 135 (108 correctas, ~7,5 s por caso) |
| Qwen 2.5 7B en Colab T4, 150 casos — v1 + reglas del prompt (29/11) | **+95 de 135** (115 correctas, 0 errores de formato, 0 tiempos agotados, 8,4–10,4 s por caso en dos corridas). Auditor: medido, no mejora (+90), queda apagado |
| Qwen 2.5 7B en Colab T4, 150 casos — partes 1 + 2 mergeadas (30/11) | **+101 de 135** |
| Qwen 2.5 7B en Colab T4, 150 casos — + control de forma de la fórmula | **+108 de 135** (119 correctas, 20 abstenciones —14 irresolubles + 6 prudentes—, 11 errores, 0 tiempos agotados, 8,8 s por caso) |
| **API Gemini 3.1 Flash Lite (Colab + túnel), 150 casos — agente final** | **+120 de 135** (89%; 0 errores de formato, **0 anomalías de telemetría**; latencia avg 6,2 s · p50 1,8 s · p95 37,7 s · máx 47,1 s, 2 casos >45 s; tabla 98,4% · tabla+notas 89,9%) |
| **Calibración ciega — track Colab Open-Weight (30 casos, 06/12)** | **+22.00 de 27** — **#1 del track** (23 ok, 6 abst, 1 error, 0 de esquema, 0 anomalías; 53.217 tokens, 4,6 s por caso) |
| **Calibración ciega — track API Propietaria (30 casos, 06/12)** | **+22.00 de 27** — **#1 del track** (23 ok, 6 abst, 1 error, 0 de esquema, 0 anomalías; 53.217 tokens, 4,6 s por caso) |

### Ramas del equipo

| Rama | Qué aporta | PR |
| --- | --- | --- |
| `parte1-auditor` | **Parte 1** (reglas del prompt: +82 → +95) y **parte 2** (controles de código: +95 → +101), con el oráculo en +131 | mergeada en `main` (24c09bd) |
| `parte1-mejoras` | Control de forma de la fórmula según la pregunta (+101 → +108 con Qwen) | #3, mergeada en `main` |
| `parte3-infra` | **Parte 3**: notebook de Colab con modo API, guía de la plataforma y resultados | #4 y #8, mergeadas en `main` |
| `fix-telemetria` | La llamada al LLM se cuenta aunque falle (anomalías de telemetría de la calibración #3) | #5, mergeada en `main` |
| `parte2-techo` | **Parte 2**: año por saldo inicial, filas con la misma fecha y escala de razón × 100 → oráculo +131 → **+134** | #12, mergeada en `main` |
| `parte1-casos-gemini` | **Parte 1**: total de la misma columna (`dev_015`) y promedio de gastos positivo (`dev_043`) | #11, mergeada en `main` |

### Qué hizo cada uno

| Integrante | Parte | Qué aportó (según commits y PRs) |
| --- | --- | --- |
| **Carolina Bravo** | Base del agente + Parte 1 — prompt, auditor y controles de forma | **Base del equipo:** Starter Kit integrado y agente v1 completo (herramientas de `src/tools.py`, flujo de `src/agent.py`, conexión con el modelo en `src/llm.py`, servidor y `scripts/test_offline.py`): +82 con Qwen, +129 sin modelo. **Parte 1:** reglas del prompt (+82 → +95 con Qwen, 2 corridas), auditor LLM-as-judge medido (+76 original, +90 arreglado: queda apagado), análisis de los 150 casos, `formula_shape_problems` en `src/agent.py` (+101 → +108, PR #3) y conteo de la llamada al LLM aunque falle (anomalías de telemetría de la calibración #3, PR #5) |
| **Alejandro Ruiz** | Parte 2 — controles de código | `review_answer` en `src/tools.py` (columna del año, filas enumeradas, agregados con un solo número, escala miles vs. millones): +95 → +101 con Qwen, oráculo +129 → +131 (PR #2). Ajuste del 06/12: oráculo +131 → +134, Qwen repetido +105 → +107; modo `--replay` de `test_offline.py` para medir sin GPU |
| **Sol Parada** | Parte 3 — Colab y plataforma | Registro del equipo en la plataforma (`Grupo 1 - UTN FRSR`, `grupo-1-utn-frsr-deae`) y calibraciones en **los dos tracks**: **+22,00 / +27 en Colab Open-Weight y +22,00 / +27 en API Propietaria, #1 en ambos**. Notebook `Challenge_Parte3_Colab_Plataforma.ipynb` con modo API (Gemini por Colab Secrets, sin GPU T4), comparación de 8 modelos Gemini (`gemini-3.1-flash-lite` = +116 / 135 en los 150 casos), diagnóstico de la anomalía de telemetría (PR #4), instalación del túnel en el PC como plan B y documentación completa de la plataforma en el README |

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
2. Antes de unir una rama a `main`: `python scripts/test_offline.py` tiene que seguir dando **+134**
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

**Orden de ejecución**: `1 → (2 y 3 solo en modo GGUF) → 2b → 4 → 5 → 6`. La celda 4 tiene que correr
antes que la 6 (si no, el server no está levantado y el túnel no sirve para nada).

> **En Colab no se desarrolla** (`AGENTS.md` §3.1): el código se edita en el PC, se sube a GitHub y
> Colab lo baja con `git pull` (celda 4). La celda 2b no es "desarrollar": configura el runtime, que
> es lo que recomienda `docs/GUIA_TRACK_COLAB.md` (línea 132) para correr con API desde Colab.

> **La celda 6 busca el repo** en `/content/team-repo` y, si no está, en el directorio actual: no
> depende de que la celda 1 se haya ejecutado en esa sesión (si se reinicia el runtime de Colab,
> `ModuleNotFoundError: No module named 'scripts'` ya no aparece).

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

### Túneles: Cloudflare, ngrok y serveo

La plataforma (servidor remoto) tiene que **alcanzar nuestro `/solve`** → hace falta una URL pública.
Hay tres opciones y la primera se cae sola:

| Opción | Cómo | Pros | Contras |
| :--- | :--- | :--- | :--- |
| **ngrok** (recomendada) | `ngrok config add-authtoken <TOKEN>` (una vez) y `ngrok http 8000` | URL estable, no la mata Cloudflare, no hay límite de creación | Hay que tener cuenta (gratis) |
| Cloudflare *quick tunnel* | `python scripts/start_tunnel.py` (o la Celda 6 del notebook) | Gratis y sin cuenta | **Devuelve `HTTP 429`** si se crean muchos túneles, y **Cloudflare los mata solos** (nos pasó: el del PC murió y el de Colab no se pudo crear) |
| serveo | `ssh -R 80:localhost:8000 serveo.net` | Sin cuenta ni instalación | A veces se cae |

💡 Si abrís una URL de **ngrok** en el navegador vas a ver su página de aviso: **no es un error**, es
ngrok pidiéndote que confirmes la visita. El Evaluador Remoto (que usa `httpx`) recibe el JSON
perfecto, y por eso el pre-vuelo y los `POST /solve` funcionan.

> El token de ngrok **nunca va al repo**: se guarda en `%LOCALAPPDATA%\ngrok\ngrok.yml` (fuera del
> proyecto) con `ngrok config add-authtoken`.

### Plataforma de evaluación

- **URL**: <http://35.254.103.29/> · **Código de invitación**: `UTN-AIENG-2026-DYT7`
- **Equipo**: `Grupo 1 - UTN FRSR` · **team_id**: `grupo-1-utn-frsr-deae` · **API Key**: `utn_...`
  (se muestra **una sola vez** al registrar → guardarla fuera del repo y compartirla por chat
  privado. **No volver a registrar**: el código de invitación es de un solo uso y cada email puede
  pertenecer a un solo equipo).

| Corrida | Track | Puntaje | Tokens | Latencia |
| :--- | :--- | :--- | :--- | :--- |
| #3 (30/11) | Colab Open-Weight | +20.00 / +27 | 49.862 | 11,1 s por caso |
| #10 (06/12) | API Propietaria (Cloud) | **+22.00 / +27** — **#1** | 53.217 | 4,6 s por caso |
| #11 (06/12) | Colab Open-Weight | **+22.00 / +27** — **#1** | 53.217 | 4,6 s por caso |

**Dónde estamos**: **#1 en los dos tracks** (Grupo 2 en Open-Weight: +20,00 · Grupo 3 en Cloud: +20,00).
Quedan **8 de 10** calibraciones en API Proprietaria y **7 de 10** en Colab Open-Weight: gastarlas solo
cuando haya un cambio real medido.

> Las dos calibraciones dieron **exactamente +22,00 con los mismos 23 ok / 6 abst / 1 error y los
> mismos 53.217 tokens**: la plataforma usa **los mismos 30 casos ciegos** en los dos tracks y, con
> `temperature=0`, el agente es determinista. El puntaje es reproducible y cualquier mejora se ve
> al instante en la próxima corrida.

**Cómo se corre una calibración**

1. Celda 6 → copiar la URL `https://xxxx.trycloudflare.com` y verificar `<URL>/health` en el navegador.
2. **Esperar 20-30 s**: el dominio recién creado tarda en propagar por DNS. Si el pre-vuelo falla,
   **no se descuenta ninguna calibración**: se espera y se reintenta.
3. Plataforma → **Ingresar** (email de un integrante + API Key `utn_...`) → **Mi Equipo** → elegí el
   **track** → pegá la URL **base** (sin `/solve` y sin `/health`) → **🧪 Ejecutar Calibración (30 casos)**.
   💡 Cada track guarda su propia URL: al cambiar de track el campo se borra, hay que pegarla de nuevo.
4. Entre corridas hay un **cooldown de 600 s**. Si se cae el túnel, la corrida queda `interrupted`
   **sin penalización**: se renueva el túnel y se usa **▶️ Reanudar** (2 reanudaciones por corrida).

**Diagnóstico de las corridas del 04/12 → qué corregir y en qué archivo**

| Hallazgo | Impacto | Dónde se arregla |
| :--- | :--- | :--- |
| 3 casos de abstención cautelosa | **−3,0 pts** | `src/tools.py` (parte 2) |
| 1 caso con `magnitude_10x` (escala) | **−2,0 pts** | `src/tools.py` (parte 2) |
| 1 caso con signo invertido | −1,0 pt | `src/agent.py` (parte 1) |
| 0 anomalías de telemetría (fix de la parte 1 aplicado) ✅ | — | — |
| 0 casos >45 s (p95 33 s) ✅ | — | — |

**Los 10 casos que todavía fallan** (150 casos de `dev_set.json`, agente final + Gemini):

| Casos | Categoría | Puntos |
| :--- | :--- | :--- |
| `dev_026`, `dev_036`, `dev_065`, `dev_090` | extracción de operandos / fórmula | −8,0 |
| `dev_040`, `dev_054`, `dev_103`, `dev_109` | abstención cautelosa (se abstienen en casos resolubles) | −4,0 |
| `dev_091` | escala: el modelo hace la resta absoluta y el GT espera el porcentaje | −2,0 |
| `dev_134` | respondió SOLVED en un caso sin respuesta | −1,0 |

Con el techo del oráculo en **+134** (solo falla `dev_054`), al agente final le quedan **15 puntos**
por ganar. Como el oráculo ya pasa 9 de estos 10 casos, **lo que falta es decisión del modelo**
(prompt y evidencia), no de los controles de código.

### Fase final (cuando la cátedra la abra)

- Hay **1 intento oficial por track habilitado** → con los dos tracks, **2 intentos** (uno en
  Open-Weight y otro en API Propietaria).
- 100 casos ≈ 15-20 min de corrida. Con p95 de 33 s y máximo de 55 s, ningún caso llegó a los 90 s
  en las calibraciones, pero el riesgo real es que **se caiga el túnel**.

> ⚠️ **Lo más importante antes de empezar**: la plataforma guarda **una URL por track**, y cada
> túnel de `trycloudflare.com` **muere cuando se apaga el runtime de Colab o la PC**. La URL que
> quedó guardada en el track Open-Weight es la de la sesión de Colab de la corrida #9, que ya está
> caída. Si se corre la final con esa URL, el pre-vuelo falla y **el intento se pierde** (no hay
> segundo intento por track).

Checklist de la final:

1. Levantar el servidor (`uvicorn src.server:app --port 8000`) **y** el túnel
   (`ngrok http 8000` en la PC, o la Celda 6 del notebook en Colab).
2. Verificar `<URL>/health` **desde la terminal** (con `httpx`/`curl`, no desde el navegador: con
   ngrok el navegador muestra su página de aviso) → tiene que decir `"status": "ok"`.
3. En **Mi Equipo**, elegir el track y **pegar la URL nueva**. Ojo: **la plataforma solo guarda la
   URL cuando se lanza una corrida** → si la pegás y no corrés nada, al recargar la página vuelve la
   URL vieja. El pre-vuelo confirma que la URL responde **antes** de consumir el intento.
4. **No cerrar** la sesión de Colab ni apagar la PC hasta que terminen los 100 casos.
5. Durante la corrida, vigilar los logs del servidor. Si el túnel se cae, la corrida queda
   `interrupted` **sin penalización** → renovar el túnel, pegar la URL nueva y **▶️ Reanudar**.

### Seguridad (regla del equipo)

- Las claves viven en **Colab Secrets** (celda 2b) o en el **`.env` local**, que está en `.gitignore`.
- **Nunca** commitear `.env`, `GEMINI_API_KEY`, `OPENAI_API_KEY` ni la API Key `utn_...` de la plataforma.
- Para compartir la API Key del equipo: por chat privado, nunca por el repo.

### Verificación antes de subir cambios

```bash
python scripts/test_offline.py     # debe dar +134 (oráculo: todo lo que no es el modelo)

# Medir cambios de src/ SIN GPU y SIN gastar cuota de API: reproduce las fórmulas
# reales de una corrida y las pasa por los controles actuales.
python scripts/test_offline.py --replay resultados/casos150_b8303c1.csv
```

El `--replay` es la forma rápida de medir un cambio de `src/tools.py` o `src/agent.py` sin
encender la T4 de Colab ni llamar a la API: repite las fórmulas que ya produjo el modelo y las
pasa por los controles de código, así se ve al instante si el control nuevo aprueba casos que antes marcaba como
incorrectos, o al revés.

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

