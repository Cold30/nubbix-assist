# ADR-004 — Generación RAG con citas verificables

Fecha: 2026-11-23. Estado: implementado offline; integración real pendiente.

## Decisión y contratos

Pipeline: `Retriever -> ContextBuilder -> GenerationProvider -> Pydantic -> CitationValidator -> RAGResponse`.
`RAGService` depende de Protocols de retrieval y generación; no importa Chroma
ni Google. El CLI compone adapters y cierra recursos con ExitStack. Se reutilizan
retrievers, manifiestos y controles de Sprints 1–3 sin cambios.

Contrato interno obligatorio: `system_answer: str`, `cited_chunk_ids: list[str]`,
`abstained: bool`. Tipos estrictos, campos extra prohibidos, texto no vacío.
Contrato público Henry: exactamente `user_question`, `system_answer`, `chunks_related`;
cada cita contiene exactamente `chunk_id`, `source`, `text`.

## Modelo y configuración

Predeterminado: `gemini-3.8-flash`. Documentación oficial consultada el 2026-11-22:

- [Catálogo: modelo Stable](https://aistudio.google.com/docs/models#gemini-3).
- [Ficha: texto y structured outputs](https://aistudio.google.com/docs/models/gemini-3.8-flash).
- [SDK: Pydantic y generación](https://googleapis.github.io/python-genai/#json-response-schema).

La revisión documental no confirma disponibilidad o cuota de esta cuenta.
Se conserva `google-genai==3.6.1` y se declara `pydantic==2.14.4`, ya instalado
transitivamente. `gemini-embedding-001` se reserva a retrieval; se rechaza como
modelo generativo.

Variables: `NUBBIX_GENERATION_MODEL`, `NUBBIX_GENERATION_TEMPERATURE` (1.0),
`NUBBIX_GENERATION_MAX_TOKENS` (4096), `NUBBIX_GENERATION_TIMEOUT_MS` (60000).
`--model` prevalece sobre entorno. Se conserva temperatura 1.0 para Gemini 3;
no se promete determinismo. Timeout SDK por request en milisegundos, un intento,
sin retries propios. Credencial y bootstrap `.env` existentes se reutilizan.

`models.generate_content` recibe `response_mime_type=application/json`,
`response_json_schema=GenerationOutput.model_json_schema()`, e instrucciones de
sistema separadas. El campo JSON Schema dedicado evita la serialización de
`additional_properties` dentro de `responseSchema` observada en SDK 3.6.1 y
rechazada por la API. Se conserva `additionalProperties=false`, `extra=forbid`
y todas las restricciones del modelo local. Ver [hotfix de transporte](hotfix-gemini-json-schema.md).
Se vuelve a validar el texto crudo con Pydantic; no se confía en `response.parsed`.
Red, auth, permisos, cuota, modelo ausente y salida bloqueada/sin texto producen
errores sanitizados, sin copiar respuestas SDK, entradas ni secretos.

## Contexto y prompt

JSON determinista con orden recibido, IDs de chunk/documento, fuente, área,
heading paths, texto original, offsets y líneas. Rechaza duplicados y mezclas de
estrategia, versión o parámetros. Admite un prefijo de relevancia de chunks completos:
default 5 y 24000 caracteres Unicode del JSON serializado. No estima tokens ni
limita el request completo. Si el primer chunk no cabe, falla antes de generar.
No saltea un chunk grande para admitir otro menos relevante. Omisiones posteriores
se registran en `RAGRun` y se advierten por stderr. Nunca recorta texto de un chunk.

Prompt empaquetado `src/nubbix_assist/prompts/rag-v1.md`, versión `rag-v1`.
Exige español, evidencia exclusiva, condiciones/excepciones, citas y abstención;
no duplica el schema. `system_instruction` se separa del envelope JSON con pregunta
y evidencia no confiable. No hay herramientas ejecutables. El escape JSON mantiene
el envelope, pero no neutraliza por sí solo una inyección semántica. Los tests fake
comprueban separación de canales y referencias, no resistencia adversarial de Gemini.

## Citas, abstenciones y fallos

Solo se aceptan IDs únicos entregados al generador. Python reconstruye fuente y
texto desde los chunks confiables. Agregar source/text/citas públicas al contrato
interno es rechazado por campos extra. Una respuesta normal requiere citas.
Un ID inventado, duplicado u omitido produce `InvalidGenerationError`, status CLI 1
y stdout vacío. No hay reparación heurística, fallback ni evidencia inventada.

Sin hits: abstención local sin generación. Con hits: el generador debe decidir
suficiencia; `abstained=true` exige citas vacías y se canonicaliza a la frase de
insuficiencia. Esa canonicalización es la única reparación textual determinista.
`RAGRun.abstained` conserva estado interno sin romper el contrato Henry. Scores de
retrieval no son umbrales de suficiencia calibrados. Fallas de infraestructura o
salidas inválidas se propagan como error; nunca se disfrazan de abstención.

## Alternativas, riesgos y Sprint 5

Se descartaron JSON libre tolerante, rutas/textos del modelo, truncación silenciosa,
frameworks de agentes, retries propios y un segundo LLM. El fake es guionado para
tests; por defecto se abstiene y no mide calidad.

Citas válidas no prueban groundedness semántico. Persisten alucinaciones, inyección,
conflictos y respuestas incompletas. Fixed-size puede separar condiciones; top-k
y presupuesto pueden omitir evidencia. Tokens de razonamiento/salida y disponibilidad
se deben validar en vivo. No se declara ausencia de alucinaciones.

`smoke-rag-google --allow-api` usa un índice Google existente, nunca reindexa.
Verifica JSON, citas y matrimonio (10 días corridos). `--include-cross-domain`
agrega capacitación HR + Finance: ambas fuentes, 500, ExpenseHub y 30. Son checks
acotados de respuestas conocidas, no una evaluación semántica completa.

Sprint 5 puede consumir `RAGRun` (prompt, IDs suministrados/omitidos y abstención)
y registrar configuración y manifiesto junto con cada corrida para evaluar
retrieval y groundedness offline por separado sobre un dataset fijo. Este sprint
no implementa golden dataset, métricas ni juez en línea.
