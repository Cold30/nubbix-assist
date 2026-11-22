# ADR-003: BM25 local y fusión por posiciones

Estado: aceptado como baseline de Sprint 3, 2026-11-22. La elección del mejor
método sigue pendiente de evaluación sobre el golden dataset.

## Contexto y decisión

Sprint 2 ya ofrece `IndexingService`, `SearchHit`, manifiestos y Chroma persistente.
Se conserva su contrato; `query` no invoca `index` ni regenera embeddings.
Los nombres de estrategia siguen siendo `fixed_size` y `structure_aware`.

`chunk_preparation.prepare_chunks` concentra la preparación usada por indexación
y BM25. No conoce proveedores ni límites de embeddings. Devuelve exactamente los
chunks v2 existentes, sin cambios de identidad, texto o metadatos.

`LexicalRetriever` construye un índice BM25 en memoria por snapshot de estrategia.
Para 18/21 chunks, una implementación pequeña con la biblioteca estándar evita una
dependencia y hace explícita la variante. No se agrega persistencia lexical: cada
invocación reconstruye estadísticas a partir del corpus actual. Se rechazan IDs
duplicados y mezclas de estrategia, versión o parámetros.

Se indexa `Chunk.context_text` (encabezados más texto original), sin prefijos de
dominio/fuente del enriquecimiento de embeddings. Se devuelve siempre `Chunk.text`
original; los encabezados son contexto, no nuevas posiciones en la fuente.

### Tokenización y BM25

Identificador: `unicode-nfc-casefold-technical-v1`. Se aplica `casefold`, luego NFC,
y la expresión Unicode `#?\w+(?:[-@.+/]\w+)*(?:\+\+|#)?`.

- Tildes y ñ se conservan; formas compuestas/descompuestas son equivalentes.
- `ExpenseHub` → `expensehub`, `MFA` → `mfa`, `#it-help` → `#it-help`.
- Se conservan compuestos como `Wi-Fi`, `it@nubbix.com`, `C++` y `C#`.
- No hay stemming, eliminación de tildes, stopwords ni expansión de sinónimos.
- Los términos de consulta se deduplican; repetirlos no modifica su peso.

Con `N` chunks, frecuencia documental `df`, frecuencia del término `tf`, longitud
`dl` y longitud media `avgdl`, se suma por término de consulta:

```text
IDF = log(1 + (N - df + 0.5) / (df + 0.5))
score = IDF * tf * (k1 + 1) / (tf + k1 * (1 - b + b * dl / avgdl))
k1 = 1.5; b = 0.75
```

Solo se devuelven coincidencias con score positivo. Una consulta sin coincidencias
devuelve `[]`; una consulta vacía falla. Un corpus sin chunks falla; un corpus
con texto compuesto solo por puntuación puede producir una lista vacía. Los
empates se resuelven por `chunk_id` ascendente.

### Semántica, fusión y presentación

`SemanticRetriever` adapta `IndexingService.query`, conserva distancia coseno y
valida los manifiestos existentes antes de pedir el embedding de consulta. Para
resolver empates incluso en el límite de corte, consulta los candidatos de toda
la colección pequeña, ordena por `(distance, chunk_id)` y aplica el límite. Esto
añade trabajo local y deberá revisarse para corpus grandes. Chroma sigue siendo
un buscador aproximado; estabilidad de orden no significa exactitud de vecinos.

`reciprocal_rank_fusion` es una función pura. Usa la posición de la primera
aparición de cada ID en cada lista, desde 1: `sum(1 / (k + rank))`. Un duplicado
no contribuye de nuevo; las posiciones originales posteriores no se comprimen.
Ausencia de una lista implica contribución cero y diagnósticos `null`.
No se suman ni normalizan distancias y scores BM25. Los empates usan ID ascendente.
Se rechazan mezclas de configuraciones y evidencia contradictoria para el mismo ID.

`HybridRetriever` pide candidatos a ambos buscadores, comprueba que los resultados
semánticos pertenecen al snapshot lexical y fusiona. `--rrf-k` acepta enteros >= 0,
con default 60. `--candidate-k` es la profundidad por buscador, con default
`max(20, top_k)` y mínimo `top_k`. El tamaño de colección limita los resultados
semánticos, y la cantidad de coincidencias positivas limita los lexicales.

El proveedor semántico puede fallar: el error se propaga y la CLI devuelve código
1 sin resultados parciales. No hay fallback silencioso a lexical. El modo lexical
no construye proveedor ni Chroma, y no necesita credenciales ni índice vectorial.
El modo semántico continúa siendo el default para compatibilidad con Sprint 2.

`RetrievalResult` conserva chunk, rank final, modo, posiciones por buscador,
distancia, score BM25 y score RRF. `_present` aplana el chunk en el JSON de la CLI,
conservando los campos de Sprint 2. Búsqueda, fusión y presentación están separadas.

## Alternativas

- Librería BM25: útil para un corpus mayor, pero innecesaria para este baseline
  pequeño; una migración deberá conservar tokenización y documentar otra variante.
- Índice lexical persistente: requeriría identidad de corpus/chunking/tokenizador
  y validación adicional; reconstruir en memoria evita cachés obsoletos aquí.
- Suma ponderada de scores: descartada porque las escalas no son comparables.
- Framework RAG: agrega abstracciones que esta necesidad todavía no requiere.
- Sinónimos, reranking y query rewriting: quedan fuera del baseline hasta medir
  errores sobre el golden dataset.

## Evidencia, límites y Sprint 4

La suite usa `unittest`, sockets bloqueados y Chroma temporal con embeddings fake.
Prueba fórmulas, duplicados, empates, aislamiento, errores, CLI y evidencia del
corpus local. Los tests funcionales caracterizan un fallo lexical conocido:
“¿Qué hago si pierdo mi notebook?” no encuentra la sección de pérdida del equipo;
“pérdida equipo corporativo” sí lo hace. El fake tampoco prueba sinónimos o calidad
semántica. Los tests de cobertura amplia no son métricas de relevancia a top-k.

El modo híbrido no se declara superior. Falta el golden dataset y la comparación
controlada de precisión/recall con igual corpus, preguntas, top-k y candidate-k.
Registrar modo, tokenizador/BM25, rrf-k, candidate-k, manifiesto y configuración
del proveedor en esa evaluación. No se usaron APIs reales durante Sprint 3.

Sprint 4 puede consumir `RetrievalResult.chunk` para citas: ID, fuente, dominio,
hash documental, estrategia, encabezados y posiciones originales ya están
disponibles. La generación y la evaluación de groundedness aún no se implementan.
