# Sprint 6.4 — cierre experimental definitivo

Fecha: 2026-11-28. Base del proyecto: `02ad22e`, con correcciones locales de Sprint 6.2
todavía sin versionar. El usuario decidió finalizar todas las ejecuciones de APIs de IA.
**No realizar más reintentos.** No se modificaron corpus, golden, prompts, validadores,
checkpoints ni resultados originales durante este cierre. No hubo staging, commits o push.

## Totales finales

| Configuración | Grounding válido | Coverage válido | Total válido/aplicable |
|---|---:|---:|---:|
| Structure-aware + Hybrid @3 | 27 | 27 | 54/54 |
| Structure-aware + Semantic @3 | 26 | 27 | 53/54 |
| Fixed-size + Hybrid @3, recuperación final | 23 | 26 | 49/54 |
| Acumulado de las tres configuraciones | 76 | 80 | **156/162** |

Son juicios finales únicos, no intentos. No sumar otra vez los 48/54 de la primera
corrida Fixed-size: es la misma configuración antes de su recuperación.
Sprint 5B conserva 107/108 y complete=false; Fixed-size conserva complete=false;
el acumulado tiene seis juicios inválidos y tampoco es un benchmark completo.
Hybrid de Structure-aware, por separado, tiene sus 54 juicios válidos.

Fixed-size final: 30 generaciones, 90 intentos reservados de generación/juez,
cero etapas pendientes, cinco errores terminales y cero intentos inciertos.
El journal contiene 30 intentos de generación, 32 de grounding y 28 de coverage.
Hubo seis nuevos intentos de juez en la recuperación; ninguno de generación.
No se registran errores HTTP. La separación mínima registrada entre transportes
en el journal acumulado es 6,770396 segundos, compatible con el limiter de 10 RPM.

## Recuperación y rechazos conservados

Se recuperó **hybrid/FI06/grounding** (fecha de pago y disponibilidad del recibo).
La respuesta del producto no cambió: cambió el raw del juez y ahora satisface el
contrato literal. El raw anterior se conserva en el archivo de recuperación.

| Etapa terminal | Pregunta | Código y causa final |
|---|---|---|
| hybrid/FI03/grounding_validation | Rendiciones y reintegros después del 25 | citation_evidence_mismatch, claims[0].citations[1].quote: cita soporte desde un chunk sin el correspondiente par exacto en evidence. |
| hybrid/FI04/grounding_validation | Aprobación de SaaS por USD 150 | context_quote_mismatch, claims[0].evidence[0].quote: el juez escribe “menores al monto USD 200”; el original dice “menores a USD 200”. |
| hybrid/FI07/coverage_validation | Cursos sin relación con la función | reference_quote_mismatch, units[0].reference_quote: `\u0033` se decodifica como 3; aparecen relaci3n, funci3n y t3cnica. |
| hybrid/MX02/grounding_validation | Equipo temporal en viaje y comprobantes | context_quote_mismatch, claims[1].evidence[1].quote: une viñetas no contiguas omitiendo la intermedia. También hay un quote de cita no literal. |
| hybrid/OO02/grounding_validation | Nombre del CISO | citation_evidence_mismatch, claims[0].citations[0].quote: falta el vínculo exacto chunk-quote en evidence. |

Son salidas inválidas del juez, no errores HTTP ni cinco respuestas incorrectas del
generador. No se relajó la validación ni se asignó puntuación a esos juicios.
La igualdad exacta de quotes puede rechazar extractos semánticamente compatibles;
es una limitación del contrato, no una razón para reparar el raw o imputar una nota.

## Comparación final Hybrid @3

Mismo golden de 30 preguntas, 27 respondibles y tres negativas. Fixed-size 80 palabras,
overlap 16; Structure-aware conserva secciones. top_k=3, candidate_k=20, RRF=60.
Mismos embeddings, generador y juez `gemini-3.5-flash-lite`, prompts y parámetros.
La única diferencia de hash de implementación frente al experimento 5B es
generation_evaluation.py, por la parametrización de estrategia de Sprint 6.2.

| Métrica | Fixed-size + Hybrid | Structure-aware + Hybrid |
|---|---:|---:|
| Precision@1, 27 preguntas | 24/27 = 88,89% | 26/27 = 96,30% |
| Precision@3, macro | 37,04% | 37,04% |
| Recall@3 por evidencia, macro | 96,30% | 100% |
| Recall@3 clásico por IDs, macro | 91,67% | 100% |
| Toda la evidencia @3 | 26/27 | 27/27 |
| Groundedness micro | 32/32 claims, 23 preguntas | 39/39 claims, 27 preguntas |
| Groundedness macro | 100%, 23 preguntas | 100%, 27 preguntas |
| Answer Coverage micro | 51/52 = 98,08%, 26 preguntas | 50/50 = 100%, 27 preguntas |
| Answer Coverage macro | 96,15%, 26 preguntas | 100%, 27 preguntas |
| Citation Pair Support micro | 38/50 = 76,00%, 23 preguntas | 40/45 = 88,89%, 27 preguntas |
| Citation Pair Support macro | 89,13%, 23 preguntas | 95,37%, 27 preguntas |
| Claim Citation Coverage | 32/32 = 100%, 23 preguntas | 39/39 = 100%, 27 preguntas |
| Citation relevance micro | 32/33 = 96,97% | 30/30 = 100% |
| Abstención correcta | 2/3 | 3/3 |
| Falsa abstención | 1/27 | 0/27 |
| Fuera de alcance respondido según contrato | 1/3 | 0/3 |
| Citas estructuralmente válidas | 30/30 | 30/30 |
| Juicios válidos/aplicables | 49/54 | 54/54 |

Retrieval excluye las tres preguntas negativas; generación/abstenciones consideran
las 30. El recall clásico acredita IDs con cualquier intersección positiva con la
evidencia; el original mide unidades de evidencia completamente reconstruidas.
No combinarlos con la misma precisión para calcular F1. Null no es cero ni éxito.
Groundedness/citas de Fixed-size tienen siete filas no aplicables o fallidas:
tres abstenciones del producto y cuatro rechazos de grounding. Coverage tiene tres
negativas no aplicables y un juicio inválido. Las poblaciones y unidades no son iguales.

HR03 se abstiene porque Fixed-size recupera cero evidencia de matrimonio en @3:
es un fallo de recuperación y falsa abstención respecto del corpus, pero no una
falla técnica del generador. Coverage válido: 0/1. OO02 admite que desconoce el nombre
del CISO, pero emite abstained=false; falla el contrato de abstención, sin inventar
un nombre. Los dos comportamientos permanecen tras recuperar exclusivamente juicios.

## Preguntas comunes

Sobre las **23** preguntas con grounding válido en ambas configuraciones:
groundedness 32/32 vs 33/33; citation pair support 38/50=76,00% vs 34/37=91,89%.
Sobre las **26** con coverage válido en ambas: 51/52=98,08% vs 49/49=100%.

Intersección estricta: **22** preguntas con grounding y coverage válidos en ambas.

| Métrica micro | Fixed-size | Structure-aware |
|---|---:|---:|
| Groundedness | 31/31 = 100% | 32/32 = 100% |
| Answer Coverage | 43/43 = 100% | 41/41 = 100% |
| Citation Pair Support | 37/49 = 75,51% | 33/36 = 91,67% |
| Claim Citation Coverage | 31/31 = 100% | 32/32 = 100% |

Los IDs de cada población están en comparison.json. Estas intersecciones excluyen
fallos y abstenciones, por lo que no sustituyen los resultados sobre todo el golden.
La descomposición del juez cambia la cantidad de claims/unidades entre respuestas.

## Contexto y decisión

Ambas estrategias recuperan y suministran tres chunks por consulta, sin omisiones.
Medias sobre 30 consultas: Fixed-size 234,3 palabras y 1.407,1 caracteres de texto;
Structure-aware 231,0 palabras y 1.405,8 caracteres. Descontando solapamientos dentro
de cada consulta, quedan 1.304,8 vs 1.405,8 caracteres únicos de fuente. Payload con
metadatos: 2.799,3 vs 2.600,2 caracteres. No son conteos de tokens ni costos de API.

**Decisión final: Structure-aware + Hybrid @3.** Recupera toda la evidencia en 27/27,
mejora P@1 y soporte de pares de citas, también sobre preguntas comunes; no presenta
falsas abstenciones y cumple las tres negativas. El volumen de texto bruto es parecido.
No se cambian defaults productivos en este cierre. Fixed-size cumple el mínimo de
20 chunks con 21; Structure-aware tiene 18. La consigna exige 20 en una estrategia.

La decisión vale para este corpus y golden pequeño. No se midió significancia,
determinismo remoto ni robustez general. Generador y juez usan el mismo modelo;
hay sesgo de autoevaluación. No se declara una nueva revisión humana del golden.
El cierre con complete=false es deliberado y conserva sus límites experimentales.

## Evidencia preparada

- fixed-original-results.json y fixed-final-results.json: proyecciones, no reportes
  originales; conservan hashes de las fuentes, identidades, métricas y errores.
- recovery-original-judgments.json: copia exacta de los seis raws archivados antes
  de la recuperación, incluidos los que volvieron a fallar.
- final-representative-judgments.json: cinco rechazos finales y FI06 recuperado,
  con raw exacto, contexto y trazabilidad. No contiene vectores ni credenciales.
- recovery-attempts.jsonl: copia exacta del journal acumulado de 90 intentos.
- closure-provenance.json: 192 etapas preservadas, archivo de invalidación,
  identidad, hashes, totales y cierre de APIs. comparison.json: recálculo offline.
- reproducibility.json, wheel-verification.json, tests-clean.txt y
  clean-environment.txt: comprobaciones de entrega desde una copia limpia.
- technical-audit.md y delivery-review.json: hallazgos y revisión de la selección.
- sprint5b-evidence/: copia exacta de la selección histórica 5B y su manifiesto.
  Las reglas -text de .gitattributes preservan los bytes de esta copia, los nuevos
  artefactos, los tres originales autorizados y los scripts operativos ante autocrlf.

Los checkpoints completos, vectores y reportes locales siguen ignorados. La operación
histórica de replay/resume necesita esos archivos y sus rutas de procedencia; la
aplicación, la suite y los flujos fake no los necesitan. No se promete reproducir
offline nuevas respuestas de un proveedor remoto. No ejecutar comandos API de los
documentos de preparación de Sprint 6.2: quedaron como instrucciones históricas.
