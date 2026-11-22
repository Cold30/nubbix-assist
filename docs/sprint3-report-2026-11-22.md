# Sprint 3 — Hybrid Retrieval

Implementado y validado el 2026-11-22 en `C:\Users\Matias\henry\nubbix-assist`.
Baseline previo: árbol limpio y 56 tests aprobados. Las interfaces inspeccionadas
fueron `Document`, `Chunk`, `IndexingService`, `SearchHit`, `VectorStore`, los
manifiestos y la CLI existente. No se cambiaron los IDs ni los chunkers v2.

## Arquitectura y archivos

| Archivo | Cambio |
| --- | --- |
| `src/nubbix_assist/chunk_preparation.py` | Preparación compartida sin proveedores |
| `src/nubbix_assist/retrieval.py` | Tokenizador, BM25, `RetrievalResult`, adaptador semántico, RRF y orquestador híbrido |
| `src/nubbix_assist/indexing.py` | Delega preparación; mantiene firmas y manifiestos |
| `src/nubbix_assist/cli.py` | Modos, configuración de candidatos/RRF y presentación de resultados |
| `tests/test_sprint3.py` | 20 tests nuevos, con subcasos para ambas estrategias y modos |
| `README.md` | Comandos, configuración, ejemplos y limitaciones |
| `docs/ADR-003-hybrid-retrieval.md` | Decisiones, fórmulas y alternativas |
| Este informe | Evidencia reproducible y alcance de la validación |

El índice lexical es un objeto independiente por estrategia, construido en memoria
desde los chunks originales. BM25 no requiere proveedor ni índice vectorial.
El adaptador semántico reutiliza `IndexingService.query` y sus verificaciones;
el híbrido comprueba coincidencia de snapshots y fusiona exclusivamente por ranks.
La CLI presenta evidencia original y diagnósticos separados.

## Validación

```powershell
.\.venv\Scripts\python.exe -B -m unittest discover -s tests -q
```

Resultado: **76 tests aprobados**, sin omisiones con los tres documentos locales.
Los tests de Sprint 3 bloquean conexiones de socket, usan embeddings fake de 128
dimensiones y Chroma real temporal. No hubo llamadas a Google ni regeneración de
sus índices. Se verificó preservación por SHA-256 de los tres documentos.

Cobertura nueva: Unicode y términos técnicos, fórmula BM25, empates estables,
fórmula RRF, presencia en una/ambas listas, duplicados, conflicto de evidencia,
aislamiento de estrategia/parámetros, errores de proveedor y CLI, corpus vacío,
archivo ausente, índice ausente/incompatible y funcionamiento lexical sin Google
ni construcción de Chroma. Se comprueba que hybrid no reindexa documentos.

Los tests sobre corpus original incluyen matrimonio, factura en ExpenseHub,
pérdida de notebook, backups y crédito de capacitación más reembolso (HR/Finance).
Las consultas de matrimonio, ExpenseHub, backups y capacitación tienen comprobación
lexical de evidencia en top 5. La pregunta de notebook registra explícitamente
el fallo de vocabulario. La comprobación híbrida con candidatos amplios verifica
evidencia/trazabilidad; no constituye una métrica de relevancia.

Chroma emite un `DeprecationWarning` existente sobre configuración legacy de
embedding function; no impide los tests.

## Ejemplos ejecutados offline

Las siguientes observaciones provienen del corpus original, con índice Chroma
temporal, `FakeEmbeddingProvider(128)`, `top_k=5`, `rrf_k=60` y profundidad de
candidatos default 20. No son resultados de Gemini ni métricas de retrieval.

Consulta: `¿Cuándo se realizan los backups de producción?`
Estrategia: `structure_aware`.

| Modo | Rank final | Sección | Diagnóstico |
| --- | ---: | --- | --- |
| lexical | 1 | IT / Seguridad de Datos y Backups | BM25 = 5.129082958792651; posición lexical 1 |
| hybrid con fake | 1 | IT / Seguridad de Datos y Backups | posición semántica 1, lexical 1; RRF = 2/61 = 0.03278688524590164 |

ID de ambos resultados:
`chk_abfc249133a10bcef5258ede13f7599997f20353bcbd130bd462ca5500256c94`.
Fuente: `data/corpus/it_manual.md`. El diagnóstico de distancia del fake fue
`0.5441576242446899`; no es probabilidad. El texto original indica la frecuencia
de cada 6 horas y retención por 90 días; no se generó una respuesta LLM.

Para repetir por CLI, usar los comandos del README con un índice fake separado;
`query` devuelve además el texto completo y todos los metadatos del chunk.

Consulta: `¿Cuál es el crédito anual de capacitación y cómo se solicita el reembolso en ExpenseHub?`
En `structure_aware` lexical, Finance / Presupuesto de Capacitación y Reembolsos
Educativos apareció primero y HR / Beneficios segundo. Con hybrid fake, HR /
Beneficios no quedó en top 5 para esa pregunta: el fake no demuestra recuperación
semántica útil. Las pruebas amplias no deben interpretarse como éxito a top 5.

Consulta: `¿Qué hago si pierdo mi notebook?`
Lexical no recuperó la sección de pérdida de equipo en ninguna estrategia;
hybrid fake tampoco la situó en top 5. Se conservó este caso para futura evaluación.
La consulta lexical `pérdida equipo corporativo` sí recupera la evidencia en top 5.

## Límites y preparación de Sprint 4

No se agregan sinónimos, stemming ni stopwords; las diferencias morfológicas y de
vocabulario siguen siendo limitaciones. BM25 y el desempate semántico sobre toda
la colección son apropiados para este corpus pequeño, no una solución de escala.
La estabilidad de empates no garantiza vecinos exactos de un índice aproximado.

La comparación del mejor modo/chunker requiere golden dataset y medición controlada
de retrieval con el mismo top-k y configuración de candidatos. No se inventaron
precision/recall ni se declaró superioridad de hybrid.

Sprint 4 puede consumir `RetrievalResult` y sus chunks para construir citas con ID,
fuente, hash, encabezados, líneas y spans originales. Generación LLM, contrato de
respuesta final y groundedness quedan pendientes. No se modificó el corpus, no
se consumió API, no se crearon commits y no se hizo push.
