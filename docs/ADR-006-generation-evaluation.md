# ADR-006 — Evaluación de generación independiente del producto

Fecha: 2026-11-26; cierre: 2026-11-27. Estado: aceptado y cerrado con
limitación documentada. Benchmark final: 107/108 juicios válidos, un rechazo
terminal correcto y `complete=false`; se finalizaron las ejecuciones API por
decisión del usuario. Base: `109d0eb`. Ver [informe final](sprint5b-report-2026-11-26.md)
y [evidencia](benchmarks/README.md). El [hotfix](hotfix-judge-validation.md)
conserva el análisis histórico de los prompts v1.

## Decisión y responsabilidades

El comando independiente `python -m nubbix_assist.generation_evaluation` compone
el `RAGService` productivo, sus retrievers y `ContextBuilder`. No llama al juez
desde `ask`, no cambia defaults, no usa el golden como contexto de generación
y no modifica Sprint 5A. Solo admite structure-aware + hybrid/semantic, por
defecto top_k=3, candidate_k=20, RRF=60, size_words=80, overlap_words=16 y BM25
k1=1.5/b=.75. Contexto: hasta cinco chunks enteros y 24.000 caracteres.

Componentes:

- `judging.py`: protocolo `JudgeProvider`, contratos Pydantic estrictos, armado
  de entradas, validación de evidencia, `FakeJudge` y adaptador opcional Google.
- `generation_metrics.py`: aritmética y agregación sin decisiones del LLM.
- `generation_evaluation.py`: composición, captura del contexto y generación,
  checkpoints por etapa, límites de llamadas, exportación JSON/Markdown y CLI.
- Prompts empaquetados `grounding-judge-v2` y `coverage-judge-v2`; generación
  conserva `rag-v1`. Se registran sus contenidos por hash y sus versiones. Los
  prompts v1 se conservan intactos para reproducir el smoke original.

Un wrapper de `ContextBuilder` captura exactamente su `EvidenceContext`, antes de
generar; otro conserva la salida cruda. El contexto del reporte incluye TODOS
los chunks suministrados, no solo los citados, el payload JSON exacto y los IDs
omitidos por presupuesto. No se modifica la API pública de RAG ni su contrato Henry.
Los errores de validación del generador preservan raw output/contexto para auditoría.

## Dos juicios separados

Grounding recibe pregunta, respuesta final del producto, contexto real e IDs
citados. Su función de armado no acepta referencias golden. El juez descompone
afirmaciones atómicas, conserva un extracto literal de respuesta y clasifica
supported/contradicted/unsupported. Supported y contradicted requieren quotes
literales con IDs del contexto; unsupported no puede inventar evidencia.

Coverage recibe pregunta, respuesta, reference_answer y las evidencias originales
con IDs, offsets y quotes ya verificados contra el corpus. Descompone unidades
esperadas, vinculadas a extractos de la referencia y evidencias, en included,
omitted e incorrect. Se exige considerar todos los IDs originales. Las unidades
incluidas/incorrectas requieren extractos exactos de respuesta; las omitidas no.
Una abstención ante pregunta respondible debe omitir todas las unidades.

Se usan dos llamadas para evitar que la referencia contamine groundedness. El
precio es mayor costo que un solo juicio conjunto. Las unidades de coverage son
descompuestas por el juez: no equivalen automáticamente a las 35 evidencias del
dataset ni tienen denominador fijo entre modelos. No se cambia el golden.

## Fórmulas y denominadores

Todas las razones se almacenan como numerator, denominator, value. value es null
cuando denominator=0 o no hay una evaluación válida. No se piden porcentajes al LLM.

| Métrica | Numerador | Denominador |
|---|---|---|
| Groundedness | Afirmaciones supported | Todas las afirmaciones factuales |
| Answer Coverage | Unidades included | Unidades esperadas included + omitted + incorrect |
| Citation pair support | Pares afirmación/cita supports | Todos los pares afirmación/cita |
| Citation relevance | IDs citados que apoyan al menos una afirmación | IDs citados, si hay afirmaciones |
| Claim citation coverage | Afirmaciones con alguna cita supports | Afirmaciones factuales |
| Structural citation validity | Salidas parseables aceptadas por CitationValidator | Salidas con diagnóstico estructural |

El juez compara cada afirmación con cada ID citado (matriz completa). Una cita
puede ser estructuralmente válida e irrelevante. El apoyo de otro chunk del
contexto conserva groundedness aunque la cita utilizada sea irrelevante.
Se cuentan referencias inventadas, duplicados, pares irrelevantes, afirmaciones
sin cita de apoyo y afirmaciones unsupported/contradicted por separado.

Los agregados por configuración incluyen micro (suma de numeradores dividida por
suma de denominadores), macro (promedio de valores definidos y cantidad de
preguntas), no aplicables/fallidos y cantidades técnicas. Un fallo de coverage
no borra groundedness válido y viceversa. Un valor indefinido nunca se vuelve 1.
Groundedness no mide veracidad del corpus ni respuesta correcta a la pregunta.

## Abstenciones y errores

Para expected_behavior=abstain: correct_abstention / inappropriate_answer.
Para expected_behavior=answer: false_abstention / answered. Cada razón utiliza
solo generaciones válidas de su población. Además se muestran total de preguntas,
generaciones evaluadas y fallidas para evitar esconder errores en el denominador.
Los fallos del juez conservan la decisión de abstención ya observada del producto.

Una respuesta vacía es fallo de contrato del generador, no abstención. La
abstención pura tiene groundedness null; coverage se evalúa solo en respondibles.
Las preguntas fuera del corpus tienen coverage null. Los errores de retrieval,
API, JSON, evidencia o citas del generador quedan como fallos técnicos; nunca
como abstenciones correctas. El contrato productivo normaliza toda abstención a
la frase estándar: se evalúa esa respuesta pública y se conserva el raw original.

## Structured output y datos no confiables

Pydantic usa strict=True, extra=forbid y contratos explícitos. Las validaciones
locales comprueban IDs, unicidad, pertenencia de citas textuales, extractos de
respuesta, cobertura de IDs golden y consistencia entre etiquetas. Verifican
trazabilidad sintáctica; no pueden demostrar entailment ni que el juez identificó
TODAS las afirmaciones o unidades esperadas.

Las entradas se serializan como JSON dentro de un sobre `untrusted_data` y los
prompts prohíben obedecer instrucciones incluidas en documentos/respuestas,
consultar conocimiento externo y calcular métricas. Esto reduce ambigüedad y
rotura del sobre, pero no garantiza resistencia semántica a prompt injection.
Se requiere revisión humana de una muestra y de casos adversariales antes de
considerar resultados reales fiables. No se ejecutan herramientas del juez.

Google usa `response_json_schema`, nunca `response_schema`, conservando el fix
HTTP 400. Las validaciones locales siguen siendo obligatorias aun con salida
estructurada. Errores serializados contienen etapa/tipo/categoría/HTTP permitido;
no incluyen mensajes libres, credenciales, headers ni traceback del SDK.

## Reproducibilidad, persistencia y fallos

Antes de consumir APIs se valida corpus/golden y el manifiesto/records del índice
structure-aware existente. La evaluación no llama a index() ni embed_documents()
en modo Google. No se reutilizan rankings del benchmark 5A: se vuelve a consultar
el índice compatible, preservando el benchmark original sin alterarlo.

El checkpoint registra la identidad completa: dataset íntegro y hash, hashes del
corpus, manifiesto de chunks/embeddings, configuración retrieval/contexto, modelos
independientes y parámetros, versiones/hashes de prompts, hashes de los módulos
Python y versiones de runtime/dependencias. Los rankings completos necesarios
para reconstruir el contexto se guardan con sus chunks exactos. Los vectores de
consulta se comparten entre modos y se conservan por hash de pregunta.

Cada run usa un directorio exclusivo; un path existente falla. `--resume --output`
autoriza actualizar solo ese run después de validar identidad y hash del estado.
Se escriben archivos por reemplazo atómico; JSON/Markdown se actualizan tras cada
pregunta, incluidos errores. Los raw del juez quedan en checkpoint aunque su
validación falle. Un cierre abrupto conserva las etapas ya guardadas. El hash
detecta corrupción accidental, no es una firma frente a edición maliciosa.
No se admiten dos procesos concurrentes sobre el mismo run.

Resume reutiliza éxitos Y errores terminales, sin nuevas llamadas para ellos.
Una salida JSON inválida queda conservada y vuelve a fallar validación. Para
reevaluar un fallo terminal se crea un nuevo run/subconjunto, de forma explícita;
no existe invalidación selectiva en ese CLI. La recuperación de Sprint 5B usó
un controlador externo sobre una copia derivada, con archivo de cada invalidación
y journal duradero, preservando 173 éxitos e identidad. No modificó el CLI ni
los módulos cuyos hashes definen la identidad experimental. Si el proceso muere después de
que el proveedor respondió y antes de persistir, esa llamada puede repetirse.
No se promete exactly-once frente a esa ventana.

Por defecto hay un intento. `--max-attempts 2|3` limita reintentos de errores
GenerationError/JudgeError explícitamente transitorios (429/500/503 del adaptador
Google), con backoff corto. JSON inválido, errores permanentes y fallos de red
desconocidos no se reintentan indiscriminadamente. Embeddings conserva el
comportamiento existente: un intento y sin reintento ciego de EmbeddingError.
El CLI devuelve 0 sin fallos, 2 con fallos por pregunta y reporte parcial, 1 si
no puede configurar/completar el run. Un error global conserva el checkpoint.

## Proveedor y juez efectivamente utilizados

Se ejecutaron smoke v2, piloto sintético de cuatro casos y benchmark de 60 filas
con gemini-3.5-flash-lite como generador y juez, configurados independientemente.
El piloto reprodujo las expectativas manuales de groundedness/coverage en sus
ocho juicios; solo constituye calibración sintética, no validación independiente.
El uso del mismo modelo introduce sesgo de autoevaluación y errores correlacionados.
No se implementó OpenRouter ni se requiere agregar proveedores para cerrar este sprint.

## Cierre y operación de recuperación

Los 48 HTTP 429 originales motivaron un rate limiter externo compartido entre
generador y juez, configurable con --rpm-limit 10, basado en time.monotonic().
Garantiza al menos seis segundos entre inicios, conserva progreso y corta ante
429. Retry-After se captura antes del saneamiento del adaptador y se respeta como
plazo mínimo persistente; sin header válido aplica 60 segundos. Límites por tanda,
ritmo y journal son configuración operativa, no identidad experimental.
Cada retry requiere liberación explícita y archivo previo de raw/error. Un
intento incierto bloquea otra tanda. No se promete exactly-once ante una caída.

El resultado final es 60 generaciones y 60 recuperaciones, 107/108 juicios
válidos y complete=false. Semantic/HR03/grounding conserva context_quote_mismatch
por “10 days corridos” frente a “10 días corridos”. No se normaliza, repara,
reclasifica ni imputa el juicio. Se detienen nuevas llamadas por decisión del
usuario: cierre del sprint con limitación, distinto de éxito total del benchmark.

## Límites experimentales

Dataset de 30 preguntas (27 respondibles y tres negativas), corpus acotado y un
solo etiquetador sin segunda revisión independiente. Mismo modelo como generador
y juez; calibración sintética de cuatro casos. Los quotes exactos no prueban
entailment ni exhaustividad. La descomposición y los denominadores varían entre
juicios; las métricas excluyen un grounding inválido de Semantic. No hay garantía
de determinismo remoto ni análisis de significancia, y no se afirma superioridad
de una configuración. En las 26 preguntas comunes, ambos tienen groundedness
38/38 y citation pair support 39/44. El informe detalla micro, macro, denominadores,
abstenciones y trazabilidad. El cierre no amplía el producto ni cambia defaults.
