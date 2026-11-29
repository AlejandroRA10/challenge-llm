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
