# Prueba con modelo real — 23/11/2026

Modelo: Qwen 2.5 7B Instruct (Q4_K_M) con llama-cpp en Colab, GPU T4. Agente v1: 1 llamada al LLM por caso.

## Los 150 casos de `data/dev_set.json`

| Métrica | Valor |
| :--- | :--- |
| Puntaje neto | **+82 de 135 posibles** (sin modelo, con oráculo: +129) |
| Correctas | 108 |
| Abstenciones correctas, en casos sin respuesta | 13 de 15 |
| Abstenciones de más (0 puntos) | 3 (dev_007, dev_054, dev_109) |
| Valor equivocado (−1) | 23 |
| Escala equivocada (−1) | 1 (dev_091, ruido conocido del dataset) |
| Respuesta inventada en un caso sin respuesta (−1) | 2 (dev_121, dev_134) |
| Errores de formato / tiempos agotados / anomalías | 0 / 0 / 0 |
| Tokens | 205.054 (unos 1.370 por caso), 151 llamadas al LLM |
| Latencia | unos 7,5 segundos por caso |

La primera prueba con 50 casos (uno de cada tres) había dado +34 de 47. Los 150 son la medida de referencia.

## Por qué falla (26 respuestas con puntos negativos)
1. **Confunde "proporción" con "porcentaje"** y "cambio de un valor que ya es %" con "variación porcentual". Multiplica por 100 cuando no corresponde o calcula una variación relativa donde se pedía una resta: dev_038, 039, 041, 050, 111.
2. **Omite términos en sumas o promedios** ("total entre 2017 y 2019", "en 5 años", "promedio de 2018 y 2019"): pone un solo número o una suma parcial. Casos dev_021, 024, 053, 065, 077, 090, 112.
3. **Celda equivocada o resta invertida** (año o fila incorrectos): dev_015, 026, 036, 040, 047, 074, 088, 106, 114, 128.
4. **Escala:** dev_093 tiene el valor correcto pero la escala mal (million en vez de thousand). dev_091 es ruido del dataset.
5. **Inventa en casos sin respuesta** (dev_121, dev_134): falta la fila que pide la pregunta, pero sus números aparecen en otro lado de la evidencia, así que el control de "número existe" no lo detecta.

## Mejoras propuestas, por impacto
1. Reglas y ejemplos en el prompt: proporción = a/b (sin ×100); "cambio en X %" = resta simple; "variación porcentual" = (nuevo − viejo) / viejo × 100. Ataca unos 5 casos.
2. Pedirle al modelo que liste cada operando con su fila y su columna, y verificar en código que haya un operando por cada año o período que nombra la pregunta. Ataca unos 7 casos.
3. Un "auditor" (segunda llamada) que revise celdas y el orden de la resta antes de responder. Ataca unos 10 casos.
4. Abstenerse si la fila o el concepto que nombra la pregunta no está en la tabla. Ataca 2 casos.

---

# Parte 1 — reglas del prompt y auditor (29/11/2026)

Mismo modelo y mismo Colab T4, los 150 casos con el evaluador oficial.

| Versión | Puntaje neto | Correctas | Valor equivocado | Inventadas | Abstenciones de más | s por caso |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| v1 (23/11) | +82 | 108 | 23 | 2 | 3 | 7,5 |
| v1 + reglas del prompt (`AUDITOR=0`) | **+95** | **115** | 20 | 2 | 2 | 10,4 |
| v1 + reglas + auditor original (`AUDITOR=1`) | +76 | 105 | 26 | 2 | 3 | 23,0 |

**Reglas del prompt:** suben 13 puntos con poco costo de tiempo. Quedan activadas.

**Auditor (segunda llamada al LLM):** empeoró. En 8 casos devolvió un solo operando en vez de la fórmula (ej. `3574 - 3497` → `3574`). Se agregó un control que descarta esas correcciones (commit "el auditor no puede reemplazar la fórmula por un solo número"), pero esa versión **todavía no se pudo medir**: Colab cortó la GPU por límite de uso. Por eso el auditor queda **apagado por defecto**; con `AUDITOR=1` se prende para medirlo.
