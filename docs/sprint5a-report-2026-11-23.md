# Nubbix Assist — Sprint 5A

Fecha: 2026-11-23. Base inspeccionada: `f56ce8d`, árbol inicialmente limpio.
Repositorio: `C:\Users\Matias\henry\nubbix-assist`.

## Alcance entregado

Evaluación de retrieval, separada de generación, completada con una corrida
real de las seis combinaciones: dos chunkings por semantic, lexical e hybrid.
La corrida utilizó Google para embeddings de consultas y los índices existentes;
lexical siguió siendo local. La implementación y los 170 tests se validaron offline.
Corpus original conservado, sin UI, reranking ni evaluación de groundedness.
Este cierre documental no realizó llamadas a Google, regeneración de embeddings,
cambios de configuración, commits ni push. Los Sprints 1–4 conservan su implementación.

Golden v1: **30 preguntas, 27 answer, 3 abstain**, con 35 unidades de evidencia.
8 HR, 8 IT, 8 Finance, 3 multifuente y 3 fuera del corpus. Ver
`data/golden/README.md`. Todas las referencias y quotes se validaron contra los
tres originales antes de ejecutar los experimentos locales.

Etiquetas manuales con ruta, quote literal y offsets Unicode LF `[start,end)`;
hashes SHA-256 fijan cada documento. El mapeo determinista conserva spans
parciales/completos, sin recuperar evidencia mediante el retriever evaluado.
Todas las unidades son obligatorias. No basta con acertar el documento.

## Archivos

| Estado | Archivo | Contenido |
|---|---|---|
| Nuevo | `src/nubbix_assist/evaluation.py` | Validador, mapeo, métricas, matriz, cache, CLI y exportación |
| Nuevo | `tests/test_evaluation.py` | 34 tests offline de Sprint 5A |
| Nuevo | `data/golden/retrieval-v1.json` | Dataset y 35 evidencias literales |
| Nuevo | `data/golden/README.md` | Esquema, distribución y límites del etiquetado |
| Nuevo | `docs/ADR-005-retrieval-evaluation.md` | Decisiones metodológicas |
| Nuevo | `docs/sprint5a-report-2026-11-23.md` | Este informe |
| Modificado | `README.md` | Comandos, metodología y estado experimental |
| Modificado | `.gitignore` | Exclusión de reportes locales generados |

Artefactos locales ignorados: `data/evaluation-reports/sprint5a-lexical-final/`
y `sprint5a-fake-final/` contienen JSON y Markdown; log completo de tests en
`data/evaluation-reports/sprint5a-tests-v1.txt`. Las primeras corridas sin
metadatos ampliados se preservaron en `sprint5a-lexical/` y `sprint5a-fake/`.

## Método y resultados reales locales

Métricas macro sobre 27 respondibles. Precision@k usa denominador k y exige
una unidad completa dentro del chunk; Recall@k exige cobertura completa por
la unión de spans de cada unidad. Hit indica alguna unidad; All indica todas.
Novel Precision descuenta chunks sin unidades completas nuevas. Los duplicados
exactos de ID consumen posición sin doble crédito. Las abstenciones producen
`null` y quedan fuera de agregados. Una evidencia partida puede dar P=0 y R=1
cuando varios chunks juntos la reconstruyen; ver ADR-005.

Evaluación BM25 real, local, sin embeddings ni índice vectorial:

| Chunking | k | P@k | Evidence R@k | Hit@k | All evidence@k |
|---|---:|---:|---:|---:|---:|
| Fixed-size v2 (21) | 1 | 0.7407 | 0.6667 | 0.7407 | 0.5926 |
| Fixed-size v2 (21) | 3 | 0.3210 | 0.8704 | 0.8889 | 0.8519 |
| Fixed-size v2 (21) | 5 | 0.2074 | 0.9074 | 0.9259 | 0.8889 |
| Structure-aware v2 (18) | 1 | 0.8519 | 0.7963 | 0.8519 | 0.7407 |
| Structure-aware v2 (18) | 3 | 0.3333 | 0.9074 | 0.9259 | 0.8889 |
| Structure-aware v2 (18) | 5 | 0.2148 | 0.9630 | 0.9630 | 0.9630 |

Novel Precision coincidió con P@k en esta corrida; las pruebas sintéticas
demuestran el caso en que overlap produce valores diferentes. Estos números
solo describen BM25 en golden v1, no declaran una estrategia ganadora.

Las seis combinaciones se ejecutaron también con `fake-hash-v1`, 768 dimensiones,
top_k=5, k=1/3/5, candidate_k=20 y RRF=60. Reporte `quality_results=false`:
verifica plumbing y reproducibilidad, no calidad de Gemini. Para BM25 se usó
k1=1.5, b=.75 y tokenizer existente `unicode-nfc-casefold-technical-v1`.

Identidades de las corridas locales:

- Corpus (hash del mapa source→hash): `70f41fdab2bd2a67f64584bd13538f8d41a0ad1a93fab84299b2466a798c01b2`.
- Golden: `77b106a325ecaa50316a8e042b5fbcda2ad5672852de2c5a92c5ffc1fd63c0be`.
- Evaluador: `retrieval-eval-v1`. Python 3.13.2, chromadb 1.5.9, google-genai 3.6.1.
- JSON incluye hashes del código, dataset íntegro, configuración, snapshots de
  chunks, spans de evidencia, rankings, resultados individuales y agregados.
- El corpus_id heredado de manifiestos Chroma usa IDs de Document y por diseño
  tiene otro hash: `323476aa7a52b95c5f93894fd0e400e7be9254894a2d2f9b013c14424a669e59`.

## Tests y verificación de índices

`python -m unittest discover -s tests -v`: **170 tests aprobados** (136 previos
+ 34 nuevos), sin llamadas Google. Cubren corpus/dataset inválido, evidencia
inexistente, offsets LF, mapeo, unión de fragmentos, huecos reales, multifuente,
overlap, duplicados, listas cortas/vacías, métricas sintéticas, agregación macro,
abstenciones, seis configuraciones fake, reproducibilidad, JSON/Markdown,
protección contra sobrescritura y guardas de autorización.

La integración usa Chroma temporal real y embeddings de consulta Google
mockeados para recorrer el camino de reutilización persistente, verifica que
no se generen embeddings de documentos y que el cache comparta consultas.
El preflight de ambos índices también se prueba antes de crear el proveedor.

Se verificaron por separado ambos índices persistentes existentes con red
bloqueada y sin inicializar Google. Estado ready, manifiestos/representaciones
compatibles, 21/18 registros. Configuración: Gemini `gemini-embedding-001`,
768 dimensiones, L2, `remote-count-v1`. El default `utf8-budget-v1` no coincide
con esos manifiestos: el comando real debe especificar su política existente.
No se reconstruyeron índices ni se regeneraron embeddings.

## Comandos reproducibles

Desde la raíz y con el entorno del proyecto activo:

```powershell
python -m unittest discover -s tests -v
python -m nubbix_assist.evaluation --modes lexical --ks 1 3 5 --candidate-k 20
python -m nubbix_assist.evaluation --backend fake --modes semantic lexical hybrid --ks 1 3 5 --candidate-k 20
```

Se generan carpetas nuevas automáticamente. Para ruta explícita, agregar
`--output <directorio-que-no-exista>`. Se conservan reportes previos.

Evaluación real ya ejecutada. Comando equivalente para reproducirla
(requiere autorización para una nueva ejecución):

```powershell
python -m nubbix_assist.evaluation --backend google --modes semantic lexical hybrid --ks 1 3 5 --candidate-k 20 --rrf-k 60 --dimensions 768 --token-policy remote-count-v1 --index-dir data/indexes/chroma --allow-api
```

Consume cuota Google solo para las preguntas. Con cache, hasta 30 embeddings
de query y 30 count_tokens bajo la política existente. No genera respuestas.
Errores detienen la corrida y no se presenta un experimento parcial como éxito.

## Límites y siguiente sprint

Dataset pequeño, un solo etiquetador, sin segunda revisión independiente;
evidencias conservadoras de líneas completas. La matriz real semantic/lexical/hybrid
ya fue ejecutada y auditada; los casos incompletos se detallan más abajo.
Sigue pendiente una segunda revisión humana independiente del etiquetado.
La reproducibilidad numérica se verificó para fake; no se garantiza bit a bit
en futuras versiones de Google/Chroma.

La granularidad modifica el crédito por chunk y el volumen de contexto a igual
k; R@k por evidencia y Novel Precision reducen algunas distorsiones, sin medir
densidad de contexto ni calidad de respuesta. No hay análisis de significancia
estadística ni ganador general; se propone una configuración candidata para
Sprint 5B. Las 3 abstenciones no tienen métricas de retrieval.

Sprint 5B podrá reutilizar IDs, preguntas, respuestas, evidencias y rankings.
Debe definir por separado captura de respuestas RAG, rúbrica/contrato del juez,
groundedness y métricas de abstención, con autorización para cualquier API real.
Nada de ese juez o de evaluación de generación se implementó aquí.

## Benchmark real completado — 2026-11-23

Medias macro sobre **27 preguntas respondibles** de golden v1; las tres
preguntas fuera del corpus tienen métricas `null` y se excluyen del denominador.
Precision y recall se muestran como proporciones; cobertura completa cuenta
preguntas con todas las unidades obligatorias recuperadas.

| Chunking | Modo | Precision@1 | Recall@3 | Precision@5 | Recall@5 | Cobertura completa@3 | Cobertura completa@5 |
|---|---|---:|---:|---:|---:|---:|---:|
| Fixed-size (21) | semantic | 0.7778 | 0.9630 | 0.2222 | 0.9815 | 25/27 | 26/27 |
| Fixed-size (21) | lexical | 0.7407 | 0.8704 | 0.2074 | 0.9074 | 23/27 | 24/27 |
| Fixed-size (21) | hybrid | 0.8889 | 0.9630 | 0.2296 | 1.0000 | 26/27 | 27/27 |
| Structure-aware (18) | semantic | 0.9259 | 1.0000 | 0.2222 | 1.0000 | 27/27 | 27/27 |
| Structure-aware (18) | lexical | 0.8519 | 0.9074 | 0.2148 | 0.9630 | 24/27 | 26/27 |
| Structure-aware (18) | hybrid | 0.9630 | 1.0000 | 0.2222 | 1.0000 | 27/27 | 27/27 |

**Configuración candidata:** structure-aware + hybrid con k=3 para la siguiente
evaluación. Logra cobertura completa en 27/27 preguntas desde k=3 y P@1 de
0.9630 (26/27), frente a 0.9259 (25/27) de structure-aware + semantic.
**Structure-aware + semantic también alcanza cobertura completa en k=3.**
La ventaja híbrida en primera posición equivale a una pregunta neta y cambia
el caso fallido: HR03 con hybrid y HR04 con semantic. No prueba superioridad
general ni significancia estadística. Fixed-size + hybrid necesita k=5 para
cubrir las 27 preguntas. La recomendación no cambia los defaults del producto.
No existe todavía evaluación de groundedness ni de calidad de las respuestas;
corresponden a Sprint 5B, junto con las abstenciones.

### Casos con evidencia incompleta en k=5

| Chunking | Modo | Caso | Recall@5 | Evidencia faltante |
|---|---|---|---:|---|
| Fixed-size | semantic | MX02 | 0.5000 | Recupera los comprobantes de Finance; falta la regla de reemplazo temporal coordinado con IT durante un viaje. |
| Fixed-size | lexical | HR03 | 0.0000 | No recupera la regla de licencia por matrimonio. |
| Fixed-size | lexical | IT08 | 0.0000 | Faltan las reglas de desactivación de accesos y devolución del equipo al salir de Nubbix. |
| Fixed-size | lexical | FI06 | 0.5000 | Recupera la fecha de pago; la evidencia de disponibilidad del recibo queda incompleta. |
| Structure-aware | lexical | HR03 | 0.0000 | No recupera la regla de licencia por matrimonio. |

Son cinco pares configuración/pregunta, correspondientes a cuatro preguntas
distintas. No hay otros casos incompletos en k=5. En k=3, fixed-size semantic
aún deja incompletas MX02 y MX03; fixed-size hybrid falla HR03. Structure-aware
lexical deja incompletas HR03, IT08 y MX02 en k=3.
HR03 ilustra el desajuste de vocabulario entre "me caso / permiso pago" y
"matrimonio". HR06 muestra el corte de evidencia: fixed-size requiere reunir
fragmentos (cobertura completa en k=3); structure-aware la recupera completa
en primera posición con los tres modos.

### Interpretación y límites de las métricas

Precision@k usa denominador fijo k, incluso con menos resultados, y acredita
un chunk distinto solo si contiene una unidad completa. No mide la densidad
de texto útil: un chunk grande puede recibir crédito con mucho texto ajeno.
El recall exige cubrir cada unidad obligatoria mediante la unión de fragmentos
de la misma fuente; solo admite huecos de whitespace descartado por el chunker.
Por eso P@k=0 y recall positivo pueden coexistir cuando la evidencia está partida.
Un P@5 cercano a 0.22 con recall perfecto es compatible con esta definición.
Novel Precision coincide con Precision en esta corrida; ello no demuestra
ausencia de solapamiento o de contexto redundante. Las métricas no sustituyen
groundedness, evaluación de abstención ni comparación a igual presupuesto de tokens.
El dataset es pequeño y de un único etiquetador; el resultado describe golden v1.

### Procedencia y conservación del reporte

Ruta original local: `C:\Users\Matias\henry\nubbix-assist\data\evaluation-reports\20261123T050616Z-8cdf5d46`.
Archivos originales: `report.json` y `summary.md`, ignorados por Git.
Fecha registrada en el JSON: `2026-11-23T05:05:43.582627+00:00` (UTC; inicio de evaluación).
El nombre del directorio corresponde a la exportación posterior.
Backend `google`, `quality_results=true`; `gemini-embedding-001`, 768 dimensiones,
L2, `remote-count-v1`. k=1/3/5, candidate_k=20, RRF=60; BM25 k1=1.5, b=0.75.
El reporte registra 30 embeddings únicos de consulta; no es un recuento de
intentos de red. No se generaron respuestas para este benchmark.

SHA-256 de los bytes originales (distintos de los hashes lógicos del dataset/corpus):

- `report.json`: `0044c8f998f82c93f11ead9bf356689e2e46b4761236ac442b9c27080cfad290`.
- `summary.md`: `d7ffcd40114a10e7c5a5557ae8799b1822eccaa76f31cbaaf48a81c3797df6cb`.
- Dataset: `77b106a325ecaa50316a8e042b5fbcda2ad5672852de2c5a92c5ffc1fd63c0be`.
- Corpus (mapa de fuentes y hashes): `70f41fdab2bd2a67f64584bd13538f8d41a0ad1a93fab84299b2466a798c01b2`.

La auditoría recalculó 2.700 valores individuales y 90 agregados sin discrepancias;
los 90 valores de la tabla de summary coinciden al redondear a cuatro decimales.
También verificó offsets, quotes y hashes de chunks, corpus y los cuatro archivos
de implementación registrados. Los 170 tests aprobados proceden de la validación
previa; no se repitieron en este cierre documental. Los reportes originales se
conservan sin modificaciones.
