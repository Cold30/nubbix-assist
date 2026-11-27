# Nubbix Assist — Sprint 5B: cierre experimental con limitación

Fecha de cierre: 2026-11-27. Base Git: `109d0ebc8c68e011cbf99cd3e4d6bf3f39a2472e`.
**Sprint cerrado por decisión explícita de finalizar las ejecuciones API.**
No equivale a benchmark completamente exitoso: `complete=false`, cero operaciones
pendientes, un juicio terminal y cero intentos inciertos. No se propone otro retry.

## Método y configuración efectiva

Golden v1: 30 preguntas, 27 respondibles y tres fuera del corpus, con 35 spans
originales. Evaluación de structure-aware con hybrid y semantic: top_k=3,
candidate_k=20, RRF=60, BM25 k1=1.5/b=.75; contexto de hasta cinco chunks y 24.000
caracteres. Generador y juez: `gemini-3.5-flash-lite`, temperaturas 1.0 y 0.0,
máximos 4096 y 8192 tokens, timeout 60 s; prompts rag-v1 y jueces v2.
Embeddings gemini-embedding-001, 768 dimensiones, L2, remote-count-v1.
No se cambiaron defaults productivos, corpus, golden, modelos, prompts o métricas.
Grounding recibe evidencia recuperada, no golden; coverage usa la referencia.
Fórmulas y contratos: [ADR-006](ADR-006-generation-evaluation.md).

## Resultados definitivos

Se reconstruyeron offline las 60 filas y se recalcularon todos los agregados y
las métricas de los juicios válidos; coinciden con el reporte final. Hay **60
generaciones, 60 recuperaciones y 107/108 juicios válidos** (53 grounding y 54
coverage). Los 30 embeddings de consulta guardados se conservaron.

| Métrica | Hybrid | Semantic |
|---|---:|---:|
| Generaciones / recuperaciones | 30/30 / 30/30 | 30/30 / 30/30 |
| Juicios válidos / aplicables | 54/54 | 53/54 |
| Filas sin errores | 30/30 | 29/30 |
| Groundedness micro (preguntas) | 39/39 = 100% (27) | 38/38 = 100% (26) |
| Groundedness macro (preguntas) | 100% (27) | 100% (26) |
| Answer Coverage micro (preguntas) | 50/50 = 100% (27) | 51/51 = 100% (27) |
| Answer Coverage macro (preguntas) | 100% (27) | 100% (27) |
| Citation pair support micro (preguntas) | 40/45 = 88,89% (27) | 39/44 = 88,64% (26) |
| Citation pair support macro (preguntas) | 95,37% (27) | 95,19% (26) |
| Citation relevance micro (preguntas) | 30/30 = 100% (27) | 29/29 = 100% (26) |
| Citation relevance macro (preguntas) | 100% (27) | 100% (26) |
| Claim citation coverage micro (preguntas) | 39/39 = 100% (27) | 38/38 = 100% (26) |
| Claim citation coverage macro (preguntas) | 100% (27) | 100% (26) |
| Validez estructural de citas | 30/30 | 30/30 |
| Citas inventadas / duplicadas | 0 / 0 | 0 / 0 |
| Pares de cita irrelevantes | 5 | 5 |
| Claims sin cita de soporte, evaluados | 0 | 0 |
| Respuestas en población answer | 27/27 | 27/27 |
| Falsas abstenciones | 0/27 | 0/27 |
| Abstenciones correctas | 3/3 | 3/3 |
| Respuestas inapropiadas fuera de corpus | 0/3 | 0/3 |
| Eventos terminales | 0 | 1 grounding_validation |

Micro suma numeradores y denominadores; macro promedia preguntas definidas.
Tres abstenciones por modo son no aplicables a grounding y coverage. En Semantic,
HR03 añade un grounding fallido: not_applicable_or_failed=4 en métricas de
grounding/citas, frente a 3 en Hybrid y en coverage de ambos. Null nunca se imputa
como éxito ni como cero. Los diferentes totales de unidades (50 y 51) son una
descomposición del juez, no una ventaja de cobertura.

La pequeña diferencia global de soporte de pares no demuestra superioridad:
sobre las mismas 26 preguntas con grounding válido, ambos tienen groundedness
38/38 y citation pair support 39/44. No hay significancia estadística demostrada.
Citation relevance evalúa referencias que apoyan al menos un claim; pair support
evalúa cada vínculo claim-cita. Una referencia puede ser útil para un claim e
irrelevante para otro, por eso relevance=100% y cinco pares irrelevantes coexisten.

## Único rechazo terminal conservado

`semantic/HR03/grounding_validation`, `context_quote_mismatch`, ruta
`claims[0].evidence[0].quote`. Pregunta: “Me caso: ¿cuánto dura mi permiso pago?”.
La respuesta del producto indica diez días corridos. El juez escribió
`- Matrimonio: 10 days corridos.` donde la evidencia dice
`- Matrimonio: 10 días corridos.`. El rechazo es correcto; también rompe la
consistencia con la cita de soporte del propio raw, que sí usa “días”. Se conserva
íntegro en [la evidencia representativa](benchmarks/sprint5b-terminal-judgment.json).
No se alteró el texto, no se relajó el validador y no se asignó un score artificial.

## Incidentes y recuperación selectiva

La corrida original tuvo 48 HTTP 429: 38 generaciones y diez juicios; además
grounding de hybrid/FI04 falló por paráfrasis de una cita. Google AI Studio,
según confirmación del usuario, tenía RPM=15, TPM=250.000 y RPD=500; el límite
principal excedido fue RPM. Los reportes no contienen telemetría de tokens ni
permiten demostrar por sí solos qué dimensión de cuota se excedió.

Se creó un derivado, archivando los 48 errores y el raw inválido de FI04 y
preservando exactamente 173 registros exitosos. Identidad y hash interno se
verificaron; originales y su evidencia no se sobrescribieron. `--resume` normal
reutiliza éxitos y fallos terminales: no recupera por sí solo raws inválidos.

Un controlador externo, cuya copia exacta se conserva como texto en
[benchmarks](benchmarks/README.md), añadió límites operativos fuera de la identidad
experimental. Comparte un RateLimiter entre generador y juez, usa monotonic() y
rpm-limit=10: al menos seis segundos entre inicios, con espaciado conservador
desde la terminación previa. Detiene nuevas llamadas ante HTTP 429, persiste el
progreso y bloquea la siguiente tanda hasta el mayor de Retry-After válido y
60 segundos; interpreta segundos y fecha HTTP. No reintenta automáticamente.

Cuatro tandas consumieron 10, 30, 60 y 21 llamadas; quedaron tres juicios inválidos.
Se archivaron esos tres raws y una última tanda de tres recuperó coverage de
hybrid/HR08 y semantic/IT05. Grounding de semantic/HR03 volvió a producir “days”.
Total: **124 llamadas de recuperación** (38 generación, 86 juicio), cero nuevos
HTTP 429 registrados y cero intentos inciertos. Con los 96 intentos originales,
hay 220 intentos de generación/juez. No incluye piloto o embeddings y no es
facturación. La separación mínima registrada de inicios figura en verification.json.

## Calibración y límites metodológicos

El [piloto sintético](benchmarks/calibration-pilot.json) contiene cuatro casos y
ocho juicios: correcto (G=2/2, C=2/2), contradicho (1/2, 1/2), parcialmente
fundamentado (1/2, 1/2) e incompleto (1/1, 1/2). Las medidas coinciden con las
expectativas manuales de esos casos. Esto demuestra sensibilidad en ejemplos
controlados, no calibración estadística ni fiabilidad general en datos reales.

Generador y juez usan el mismo modelo, con sesgo potencial de autoevaluación y
errores correlacionados. El corpus es pequeño y específico; golden tiene un solo
etiquetador, 30 preguntas y solo tres negativos, sin segunda revisión independiente.
Los contratos literales verifican trazabilidad, no entailment ni exhaustividad
de claims/unidades. No hubo revisión humana exhaustiva de todas las etiquetas.
Persistir configuraciones y outputs no garantiza determinismo futuro del proveedor.
Groundedness no demuestra veracidad externa del corpus ni utilidad de la respuesta.
El juicio inválido restante excluye HR03 de las métricas de grounding/citas de
Semantic, por lo que no se extrapola su 100% a las 27 respondibles.

## Evidencia, verificación y entrega

[Índice de evidencia](benchmarks/README.md): proyecciones de Sprint 5A y 5B,
piloto sintético, raw terminal, archivos de procedencia, journal e invalidaciones
históricas. Se revisaron secretos y se excluyeron corpus completo, .env, claves,
vectores e índices. Los extractos no sustituyen los reportes originales; incluyen
sus hashes y distinguen proyección de copia exacta. `data/evaluation-reports/`
sigue ignorado por Git. No se publica ni se sube nada en este cierre local.

Controles del cierre: suite completa `python -B -m unittest discover -s tests -v`:
**235 tests aprobados, cero omisiones**. Controlador externo: **14 tests aprobados**,
con reloj simulado. `python -B -m pip check`: No broken requirements found.
`git diff --check`: sin errores. También se revisó whitespace en los archivos
nuevos, que Git no incluye en el diff mientras sigan sin seguimiento. Logs
completos conservados localmente; resumen en [validation.txt](benchmarks/validation.txt).
Los controles no requieren inferencia remota.

Preparado para Sprint 6: auditoría académica, revisión de rúbrica y entrega final.
Sprint 5B se cierra con limitación documentada, no como éxito técnico total.
Durante este cierre no hubo API, cambios productivos, commits ni push.
