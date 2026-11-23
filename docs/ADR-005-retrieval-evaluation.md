# ADR-005: Golden dataset y evaluación offline de retrieval

Fecha: 2026-11-23. Estado: aceptado para Sprint 5A.

## Contexto

El PI M2 requiere >=25 preguntas y comparar dos chunkings con precision/recall.
Los IDs y la cantidad de chunks cambian por estrategia. Etiquetar documentos
enteros o usar el retriever para crear su propia verdad inflaría los resultados.
Las evaluaciones de generación y groundedness pertenecen al Sprint 5B.

## Decisión

1. Golden v1 manual con 30 preguntas: 24 de dominio, 3 multifuente, 3 fuera del
   corpus. Cada respuesta tiene una o varias unidades obligatorias de evidencia.
   Todas las unidades son necesarias; no hay grupos alternativos en v1.
2. La evidencia principal es `(source, start_char, end_char, quote)` sobre texto
   Unicode normalizado a LF. Los hashes SHA-256 fijan los tres originales.
   Se validan offsets y coincidencia exacta antes de cualquier proveedor.
3. Mapear intersecciones de spans por fuente usando los chunks deterministas
   existentes. Guardar tanto intersecciones parciales como contenciones completas.
   Validar la reconstrucción completa de todas las evidencias en ambos snapshots.
   El ranking no participa en el etiquetado.
4. Precision@k = chunks distintos entre los primeros k que contienen al menos
   una unidad completa / k. Un resultado parcial no demuestra una regla completa.
   Menos de k resultados deja slots sin crédito; IDs repetidos consumen slots.
   Chunks distintos con evidencia equivalente pueden elevar esta precisión clásica:
   reportar además Novel Precision@k, que solo acredita un chunk cuando añade
   alguna unidad completa aún no acreditada por resultados anteriores.
5. Recall@k = unidades completamente cubiertas por la unión de spans recuperados /
   unidades obligatorias. Una regla partida cuenta solo al reconstruirse toda.
   Se permiten únicamente huecos de whitespace descartado por el chunker;
   ningún carácter no blanco puede faltar. No es recall clásico de IDs de chunks.
   Hit Rate@k indica alguna unidad completa; All Evidence@k indica todas.
   Cada pregunta pesa igual en la media macro; cada unidad pesa igual dentro
   de la pregunta. P@k puede ser cero con recall positivo si solo la unión completa
   de varios chunks reconstruye la regla. Es intencional y queda documentado.
6. Abstenciones: métricas `null`, fuera del denominador macro. Recuperar texto para
   una pregunta no respondible no mide abstención. Conservar ranking para Sprint 5B.
7. Matriz de seis combinaciones, k=1/3/5, candidate_k=20 por rama híbrida, RRF=60,
   BM25 k1=1.5 y b=.75, desempate existente por ID. Se consulta una vez a max(k)
   y se evalúan prefijos. Candidate_k se limita naturalmente por la cantidad
   disponible (21/18). SemanticRetriever existente ordena todas las distancias
   antes del corte para resolver empates; no se modifica ese comportamiento.
8. Reutilizar Chroma y sus verificaciones completas de manifiesto/representación.
   Preflight de ambos índices antes de crear el proveedor. No existe camino de
   indexación ni reconstrucción en el runner real. Cache de embeddings de query
   compartida entre modos/estrategias para el mismo modelo en una ejecución.
9. Google requiere `--allow-api`; lexical es local. Fake usa vectores hash en
   memoria y se marca `quality_results=false`. No sustituye resultados Gemini.
10. JSON con dataset íntegro, hashes, runtime, configuración, manifiestos, spans,
    rankings, scores individuales y agregados; Markdown con tabla comparativa.
    Directorio nuevo exclusivo por corrida; nunca sobrescribir reportes.

## Consecuencias y límites

El recall por evidencia permite comparar una verdad común; la precisión depende
de la granularidad. Un chunk grande puede contener la evidencia junto con texto
irrelevante y recibir el mismo crédito que uno pequeño. Novel Precision expone
redundancia pero también depende de orden y segmentación. No son evaluaciones
de densidad de contexto, generación, groundedness ni significancia estadística.
La cobertura de todas las unidades ayuda a distinguir respuestas multifuente
incompletas de un simple hit. No elegir una estrategia solo por estos agregados.

Se prefieren líneas/reglas originales conservadoras, sin umbrales de similitud
ni jueces LLM. Esto puede penalizar fixed-size si corta una línea larga: reportar
el mapeo completo y el recall por unión permite auditar ese efecto. El dataset
es pequeño, redactado por un único etiquetador y aún no tiene revisión independiente.
Los tres casos fuera del corpus no constituyen un benchmark de abstenciones.

Alternativas descartadas: IDs de chunks como truth; relevancia por documento;
autogenerar labels mediante el mismo retriever; usar embeddings fake para
seleccionar un ganador; introducir groundedness o reranking en este sprint.
