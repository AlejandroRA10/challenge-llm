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

Mismo modelo (Qwen 2.5 7B Q4_K_M, llama-cpp 0.3.37) en Colab T4, los 150 casos con el evaluador oficial.

| Versión | Puntaje neto | Correctas | Valor equivocado | Escala | Inventadas | Abstenciones de más | s por caso |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| v1 (23/11) | +82 | 108 | 23 | 1 | 2 | 3 | 7,5 |
| v1 + reglas + auditor original (`AUDITOR=1`) | +76 | 105 | 26 | 1 | 2 | 3 | 23,0 |
| **v1 + reglas del prompt, commit `b8303c1` (auditor apagado)** | **+95** | **115** | 17 | 1 | 2 | 2 | **8,4** |

La fila de `b8303c1` se corrió **dos veces** con el mismo resultado (+95). La segunda corrida guardó cada caso:
[`resultados/casos150_b8303c1.csv`](resultados/casos150_b8303c1.csv) (los 150, con pregunta, fórmula correcta, fórmula nuestra, puntos, causa y tiempo).
Latencia: promedio 8,4 s, mediana 8,3 s, máximo 14,2 s (límite del evaluador: 90 s). 151 llamadas al LLM, 281.807 tokens. 0 errores de formato, 0 tiempos agotados.

## Contra la base del 23/11, caso por caso
- **Arreglados (12):** dev_007, 015, 024, 036, 038, 039, 053, 065, 074, 106, 111, 128. Sobre todo proporción/porcentaje y sumas por rango de años, que son las reglas nuevas del prompt.
- **Empeoraron (5):** dev_019, 056 (año equivocado), 094, 138 (resta invertida), 105 ("porcentaje de" calculado como variación).
- **Iguales (133).** Cuenta: 11 casos pasan de −1 a +1 (+22), dev_007 pasa de 0 a +1 (+1) y 5 pasan de +1 a −1 (−10): +82 + 13 = **+95**.

## Los 22 casos que no suman (todos)
| Causa | Casos | Puntos perdidos | Quién lo ataca |
| :--- | :--- | :--- | :--- |
| Celda o año equivocado | 019, 021, 026, 047, 056, 112, 114 | 7 × −1 | Parte 1 (prompt) / Parte 2 (control) |
| Orden de la resta | 094, 138, 088 (además suma incompleta) | 3 × −1 | Parte 1 |
| Tipo de fórmula | 050 (% de una tasa → resta), 105 ("porcentaje de" → a/b×100), 077 ("average increase" = promedio de los dos valores), 040 (% con suma de dos filas) | 4 × −1 | Parte 1 |
| Suma incompleta | 041 (faltó 798), 090 ("within 5 years" con 4 plazos, usó 3) | 2 × −1 | Parte 2 (un número por año/plazo) |
| Escala | 093 (fórmula bien, escala million en vez de thousand), 091 (ruido del dataset) | 2 × −1 | Parte 2 (`detect_scale_hint`) |
| Inventa en caso sin respuesta | 121, 134 (falta la fila; usa números de otra) | 2 × −1 | Parte 2 (abstenerse si falta el rubro) |
| Abstención de más | 054, 109 (la tabla no muestra el año pedido de forma literal; la regla de años se abstiene) | 2 × 0 | Aceptado: la regla evita más −1 de los que cuesta |

## Auditor arreglado — medido (commit `dfdabec`, `AUDITOR=1`)

| Versión | Puntaje neto | Correctas | Valor equivocado | Abstenciones de más | s por caso | Llamadas al LLM |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| Sin auditor (`b8303c1`) | **+95** | **115** | 17 | 2 | **8,4** | 151 |
| Con auditor arreglado | +90 | 112 | 19 | 3 | 22,3 (máx. 48,9) | 286 |

Qué hizo el auditor en los 150 casos: confirmó 86 fórmulas, en 29 no respondió en formato válido (se mantuvo la original), descartamos 17 correcciones suyas por el control nuevo (tenían menos números que la original), aceptamos 1 corrección, y pidió abstenerse en 2 (1 aplicada, porque marcó que faltaba el rubro; la otra no).

Caso por caso contra la versión sin auditor (solo cambian 4 de 150):
- **dev_047**: el auditor detectó que la fórmula era inválida (`318928 - 318928`) y se abstuvo. Pasa de −1 a 0. Es el único aporte del auditor.
- **dev_043, dev_060, dev_065**: pasan de correctos a equivocados, pero **no por el auditor** (en los tres dijo "OK" o se descartó su cambio). La **primera respuesta del modelo** salió distinta que en la corrida sin auditor. Qwen en la GPU no da exactamente la misma respuesta en todas las corridas, aun con temperatura 0. Las dos corridas sin auditor dieron +95 las dos veces.

**Decisión:** el auditor queda **apagado** (`AUDITOR=0`, valor por defecto). Medido, aporta 1 caso (+1 punto) y cuesta 2,7 veces el tiempo por caso; no supera a la versión sin auditor. Resultados completos: `casos150_auditor1.json` en el Drive del grupo.

---

# Parte 2 — controles de código (29/11/2026)

Todo en `src/tools.py` (`review_answer` + escala) y un gancho en `src/agent.py` (paso 3c). Si un control marca
la fórmula, el agente le explica el problema al modelo **una vez**; si sigue mal, se abstiene (0 en vez de −1).

**Cómo se midió, sin GPU:** `scripts/test_offline.py --replay resultados/casos150_b8303c1.csv` repite la fórmula
exacta que dio Qwen en cada uno de los 150 casos (la corrida `b8303c1`). Sin controles reproduce el **+95**
de Colab, así que la medición es fiel. En el reintento el "modelo" repite la misma fórmula: el resultado es un
**piso**, con Qwen real el reintento puede convertir alguna abstención en acierto.

| Versión | Oráculo (techo) | Qwen repetido (`--replay`) | `--naive` |
| :--- | :--- | :--- | :--- |
| Parte 1 (`3436873`) | +129 | +95 | +129 |
| **Parte 1 + Parte 2** | **+131** | **+101** | **+131** |

| Control | Qué exige | Casos que arregla | Marca respuestas correctas |
| :--- | :--- | :--- | :--- |
| `check_year_columns` | cada operando sale de la columna de un año que nombra la pregunta ("change between 2017 and 2019" → solo 2017 y 2019; "total … between 2017 and 2019" → los 3 años) | dev_019, dev_056 (−1 → 0) | 0 de 150 |
| `check_listed_rows` | si la pregunta enumera una fila con "and" ("land and leasehold improvements"), esa fila aporta un número | dev_041 (−1 → 0) | 0 de 150 |
| `check_single_number_aggregate` | "sum / average / total of all…" no se responde con un solo número | dev_134 (−1 → abstención correcta, 0) | 0 de 150 |
| Escala (`_table_too_big_for_millions`) | si la única pista es "X million" en las notas pero la tabla, leída en millones, sería >50 veces ese monto, la tabla está en miles | dev_093 (−1 → +1) | escala correcta en 133 de 135 (antes 132) |

**Probado y descartado** (marcaban más aciertos que errores): exigir cada fila cuyo nombre aparece en la
pregunta (6 aciertos perdidos por 3 errores evitados) y abstenerse si una sigla de la pregunta (APAC, EBITDA)
no está en la evidencia (0 errores evitados, 2 aciertos perdidos).

**Quedan sin control de código** (son de lectura del modelo, Parte 1): fila equivocada con el año correcto
(dev_026, 114, 112, 021), orden de la resta (094, 138, 088), tipo de fórmula (050, 105, 077, 040), dev_121
(APAC: la sigla no está en la tabla pero sí en las notas), dev_090 y dev_091 (ruido del dataset).

**Riesgo:** los controles se ajustaron con estos 150 casos. Se diseñaron para no marcar ninguna fórmula
correcta, pero la calibración (30 casos ocultos) es la prueba real.

# Parte 1 — controles de forma de la fórmula (30/11/2026)

`formula_shape_problems` en `src/agent.py` (paso 3c, junto a `review_answer` de la Parte 2): si la forma de la
fórmula no coincide con lo que pide la pregunta, el modelo recibe el problema y tiene un reintento; si sigue mal, ABSTAIN.

| Control | Qué marca |
| --- | --- |
| "percentage of X in/of Y" (sin palabras de cambio) | una resta → pide parte / total × 100 |
| "average" / "mean" sin "percent" | un `* 100` → promedio sin × 100 |
| "absolute (percentage) change" | una división → resta simple |
| cambio entre dos años, `a - b` | `a` del año anterior y `b` del posterior → año reciente − año anterior |

Medido con Qwen 2.5 7B en Colab T4, 150 casos, mismo script que `main`:

| Versión | Neto | Correctas | Abstenciones | Errores | s por caso |
| --- | --- | --- | --- | --- | --- |
| `main` 24c09bd (Partes 1 + 2) | +101 | 116 | 19 | 15 | 8,3 |
| `parte1-mejoras` df9e572 | **+108** | 119 | 20 (14 irresolubles + 6 prudentes) | 11 | 8,8 (máx 20,6) |

Caso por caso cambian solo 4, todos para mejor: dev_105, dev_050 y dev_094 pasan de error a correcto (el reintento
corrige la fórmula) y dev_077 pasa de error a abstención. Ninguno empeora. Test offline: +131 (ninguna fórmula
correcta del dev_set queda marcada). CSV y JSON de las dos corridas: Drive del grupo, carpeta Challenge.

# Telemetría (30/11/2026)

En la calibración #3 salieron 2 casos con "anomalía de telemetría": si la llamada al LLM fallaba (timeout o red),
`_Run.ask` no la contaba y el caso salía con `usage = {0, 0, llm_calls: 0}`. Ahora la llamada se cuenta siempre y,
si falla, se suman los `prompt_tokens` estimados (~4 caracteres por token) con un paso `llm_error` en la traza.
Timeout simulado: antes 0 llamadas y 0 tokens; ahora 1 llamada y 1.232 tokens, sin anomalía (PR #5).

parte1-casos-gemini
# Parte 1 — casos que dejó Gemini (05/12/2026)

Sobre los 6 casos que marcó Sol en la corrida con Gemini 3.1 Flash Lite (+116):

| Caso | Qué se hizo | Por qué |
| --- | --- | --- |
| dev_015 | Control nuevo (`_total_column_problems`): en "X as a percentage of the total…", el total sale de la **misma columna** que la parte; si no, un reintento indicando el total correcto | Gemini dividió 650 por el total general (7478) en vez del total de su columna "Less Than 1 Year" (3423) |
| dev_043 | `positive_average_of_costs`: el promedio de una fila de gastos/costos cuyos valores están todos entre paréntesis se informa positivo | El dataset toma el gasto en valor absoluto; el modelo aplicó bien la convención contable y daba −153.391 |
| dev_065 | Sin cambio de código: falta el número de acciones en la fórmula. Lo que lo caza es el auditor (`AUDITOR=1`); hay que medirlo con Gemini | Con Qwen 7B el auditor bajaba el puntaje; con un modelo más fuerte puede cambiar |
| dev_026 | Sin cambio | El GT usa la fila "Other" de los **activos** diferidos (16 − 29), pero la pregunta pide "Other deferred tax **liabilities**" (10 − 14, lo que respondió el modelo). Forzarlo sería ajustarse a un error del dataset |
| dev_036 | Sin cambio | Los valores (4.3 y 19.6) están en las notas, no en la tabla; no hay una regla general que no rompa otros casos |
| dev_134 | Sin cambio | Al dataset le falta la fila "Liabilities"; los números que usa el modelo sí están en la tabla |

Verificación: test offline **+131** (ninguna de las 135 fórmulas correctas queda marcada o reescrita) y replay de las
corridas reales de Qwen sin cambios (b8303c1: +105, df9e572: +108). Con Gemini falta medirlo: se espera que dev_043
pase a correcto (+2) y dev_015 dependa del reintento (+2 si lo corrige, +1 si se abstiene).

# Parte 2 — techo del oráculo +131 → +134 (06/12/2026)

Los 3 casos que se perdían **aunque el modelo acertara** (oráculo) más dos errores reales de Qwen.

| Prueba | Antes | Ahora |
| :--- | :--- | :--- |
| Oráculo (`test_offline.py`) | +131 | **+134** |
| `--naive` (inventa en los 15 sin respuesta) | +131 | **+134** (los 15 siguen frenados) |
| Qwen repetido (`--replay resultados/casos150_b8303c1.csv`) | +105 | **+107** (piso) |

| Cambio | Caso | Antes → ahora | Marca fórmulas correctas |
| :--- | :--- | :--- | :--- |
| `missing_question_years`: si la pregunta pide el saldo **final** ("end of period") del año Y y la tabla tiene la columna de saldo **inicial** de Y+1 ("Beginning of Period (1/1/19)"), el año Y está en la tabla | dev_109 | abstención → el modelo puede responder (oráculo +1) | — (los 13 casos sin respuesta que detecta la regla siguen detectados) |
| `refine_scale_from_expression`: fórmula con forma de razón × 100 → escala `percent` | dev_091 | −1 → +1 con el oráculo | 0: las 46 fórmulas correctas con esa forma son `percent` |
| `check_repeated_date_rows`: varias filas con la misma fecha como rótulo ("Jun-2018" dos veces) y la pregunta nombra esa fecha → hay que usar todas | dev_040, dev_088 | −1 → 0 con Qwen repetido (con el modelo real, el reintento puede dar +1) | 0 (la versión con cualquier rótulo marcaba 8) |

**Descartado:** dejar de abstenerse cuando el año faltante aparece en las notas (sugerencia para dev_054/dev_109).
De los 13 casos sin respuesta que detecta la regla, **7 mencionan el año en las notas**: se arriesgaban 7 × −1 para
ganar 2. dev_054 queda como abstención (0): su fórmula usa un dato de las notas (97,2 = amortización del año) para
reconstruir 2017 a partir de 2018, y no hay una regla general que lo distinga de los casos sin respuesta.

**Con el modelo real**, dev_091 probablemente siga en −1: la pregunta dice "change" y el GT calcula una variación
**porcentual**, así que el modelo escribe una resta (lo correcto en los demás casos). Es ruido del dataset.

**Tokens:** solo agrega un reintento en los casos que marca el control nuevo (2 de 150 con Qwen); el resto no cambia.
main
