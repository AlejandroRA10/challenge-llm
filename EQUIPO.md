# Nuestra solución — cómo está armada y cómo usarla

Primera versión del agente (nivel 1 con guardrails). Va sobre el Starter Kit oficial: **no se tocaron**
`src/schemas.py`, `src/evaluator.py` ni `data/dev_set.json`.

## Qué archivos son nuestros

| Archivo | Qué hace |
| :--- | :--- |
| `src/tools.py` | Las herramientas deterministas: calculadora segura (`safe_calculate`), vista alineada de la tabla (`inspect_table`), búsqueda en notas (`search_notes`), detección de escala (`detect_scale_hint`), verificación de que los números existan en la evidencia (`verify_operands_grounded_in_evidence`) la regla de años faltantes (`missing_question_years`) y los controles de la fórmula del modelo (`review_answer`, Parte 2: columna del año pedido, filas enumeradas, agregados con un solo número). |
| `src/llm.py` | Conexión con el modelo. Elige solo según variables de entorno: modelo local en Colab (`LOCAL_MODEL_PATH` + `RUNTIME_ENV=colab`) o una API vía LiteLLM (`DEFAULT_MODEL` + la clave en `.env`). |
| `src/agent.py` | La lógica: arma la evidencia con las herramientas, le pide al modelo **solo la fórmula** (nunca la cuenta), verifica los números, calcula y devuelve la respuesta. Ante cualquier duda o error, se abstiene. |
| `src/server.py` | Igual que el original, pero `/solve` llama al agente. |
| `scripts/test_offline.py` | Prueba todo el sistema sin modelo real, con un "oráculo". |
| `requirements.txt` | Se agregó `litellm` (para el track con API). |

## Cómo funciona un caso

1. Las herramientas preparan la tabla alineada (fila → columna: valor), los párrafos relevantes y la escala esperada.
2. **Regla de años faltantes:** si la pregunta nombra un año que no está en ninguna celda de la tabla, el agente se abstiene. En los 150 casos de práctica detecta 13 de los 15 casos en los que hay que abstenerse, a costa de 2 abstenciones de más.
3. El modelo devuelve un JSON con el veredicto y una expresión aritmética con números tal cual aparecen.
4. Si algún número de la expresión no existe en la tabla ni en las notas, se le avisa al modelo **una vez** para que corrija; si insiste, se abstiene.
5. `safe_calculate` hace la cuenta. La escala sale de `detect_scale_hint` (acierta 132 de 135 en el dev set) y se pasa a `percent` si todos los operandos son celdas con `%`.

## Resultado sin modelo (prueba del "oráculo")

`python scripts/test_offline.py` simula un modelo que siempre elige bien la fórmula. Sirve para medir el techo
de todo lo que no es el modelo:

- **+129 de 135** posibles, 0 errores de formato, 0 anomalías de telemetría.
- Con `--naive` (un modelo que inventa en los casos sin respuesta) también da +129: los guardrails frenan los 15.

El puntaje real va a depender de cuán bien elija la fórmula el modelo.

## Cómo correrlo

**En la compu (track API):**

```bash
pip install -r requirements.txt
# crear .env (NO se sube a GitHub) con, por ejemplo:
#   GEMINI_API_KEY=...
#   DEFAULT_MODEL=gemini/gemini-2.5-flash
#   RPM_LIMIT=10
uvicorn src.server:app --host 0.0.0.0 --port 8000
python scripts/run_local_eval.py --limit 20 --verbose
```

**En Colab (track Open-Weight):** el notebook oficial `notebooks/Colab_Starter_Template.ipynb` ya exporta
`LOCAL_MODEL_PATH` y `RUNTIME_ENV=colab`; nuestro `src/llm.py` los lee solo. No hay que cambiar nada.

## Próximas mejoras posibles

- Probar el prompt con el modelo real y mirar en el visor (`python scripts/viewer.py --open`) en qué se equivoca.
- Pasar a nivel 2 (agente que pide filas o párrafos con herramientas) si los errores son de lectura de tabla.
- Un segundo modelo "auditor" que revise el orden de la resta y la escala antes de responder (nivel 3).
