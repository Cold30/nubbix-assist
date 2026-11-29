# Cierre para entrega — 2026-11-28

**Listo para publicar la entrega local, con limitaciones explícitas.** El remoto
[Cold30/nubbix-assist](https://github.com/Cold30/nubbix-assist) es público, verificado
mediante metadatos de GitHub. Los cambios locales todavía requieren commit y push
manuales. No se ejecutaron APIs de IA ni operaciones de versionado en este cierre.

## Verificación académica

“Cumple” se refiere a los archivos locales previstos para publicación, no a que
ya estén todos disponibles en el remoto. No se asigna una nota académica.

| Requisito | Estado | Evidencia concreta / límite |
|---|---|---|
| Tres originales Markdown, autorización e inclusión | Cumple local | `data/corpus/{hr_policies,it_manual,finance_processes}.md`; autorización declarada por el desarrollador en [procedencia](academic/sprint64/closure-provenance.json); hashes originales intactos |
| Ingesta reproducible por comando | Cumple | README: `python -m nubbix_assist.cli ... index --strategy both`; demo offline ejecutada nuevamente |
| Dos estrategias por parámetro y al menos 20 chunks | Cumple | Fixed-size 80/16: 21; Structure-aware: 18; [etiquetas recalculadas](academic/sprint62/expected-chunks-v1.json) idénticas |
| Vector DB persistente, índices separados | Cumple | `vector_store.py`, `index_schema.py`, tests de persistencia y aislamiento; Chroma |
| Retrieval híbrido y combinación documentada | Cumple | `retrieval.py`, ADR-003 y README: BM25 + vectores, RRF=60, candidate_k=20 |
| Generación con chunks recuperados | Cumple funcional | `context.py`, `rag.py`, prompt versionado; respaldo evaluado, sin garantía semántica universal |
| JSON user_question/system_answer/chunks_related y citas rastreables | Cumple | `rag_models.py`, `CitationValidator`; [ejemplo positivo real](readme-example.json) cotejado |
| Golden ≥25, sinónimos y multidocumento | Cumple | 30 preguntas, 35 unidades de evidencia; canonical SHA-256 intacto |
| Etiquetas de chunks por estrategia | Cumple | IDs completos/parciales derivados de offsets y hashes; artefacto recalculado sin diferencias |
| Revisión humana acreditada | Cumple por declaración | [30 registros](golden-review.md), desarrollador, 2026-11-28 Argentina, tres negativos contrastados con corpus completo; sin correcciones |
| Evaluación independiente de retrieval y generación por estrategia | Parcial en completitud | Ambas medidas; Fixed-size 49/54 juicios válidos; Structure-aware Hybrid 54/54; seis inválidos acumulados, no imputados |
| Precision y Recall, mismo dataset/top_k | Cumple | Hybrid @3, 27 respondibles; [comparación](academic/sprint64/closure.md) con Precision@3, recall por evidencia y por IDs; negativas excluidas |
| Groundedness LLM-as-judge con respaldo en citas | Parcial en completitud | Métricas de grounding, soporte de pares y cobertura de claims; rechazos del juez excluidos y denominadores explícitos |
| Comparación numérica y decisión en README | Cumple | Structure-aware + Hybrid @3; evidencia favorable, sin afirmar significancia estadística |
| Prompts externalizados/versionados | Cumple | Cinco archivos empaquetados en `src/nubbix_assist/prompts/`; hashes preservados |
| Setup, ejemplo JSON, variables y dependencias | Cumple | README, `.env.example`, `pyproject.toml`; [instalación limpia previa](academic/sprint64/reproducibility.json), comandos actuales verificados |
| Repositorio público y autocontenido | Cumple local, publicación pendiente | Corpus y artefactos en lista; runtime y tests no requieren índices/rutas locales; replay íntegro histórico requiere checkpoints privados |
| Bonus: rechazo honesto, negativos, abstención y ejemplo | Cumple con errores medidos | Tres negativos; abstenciones correctas 2/3 Fixed-size, 3/3 Structure-aware; falsa abstención Fixed-size 1/27; ejemplo fake identificado y casos en cierre experimental |
| Transparencia del uso de IA | Cumple | README distingue ChatGPT, Codex y supervisión del desarrollador; revisión declarada separada de comprobaciones automatizadas |

## Resultados y límites conservados

**90/90 generaciones**, **156/162 juicios válidos**: Structure-aware Hybrid 54/54,
Semantic 53/54 y Fixed-size Hybrid 49/54. No contar el Fixed-size original otra vez.
El histórico Structure-aware conserva 107/108 y `complete=false`; Fixed-size final
conserva `complete=false`. Los seis rechazos son de validación del juez, no errores
HTTP ni seis respuestas incorrectas del generador. No se autorizan más reintentos.

Groundedness Hybrid: Fixed-size 32/32 claims (23 preguntas), Structure-aware 39/39
(27 preguntas). Las poblaciones difieren. La comparación común y los denominadores
completos están en el cierre experimental. Un golden pequeño y el mismo modelo como
generador/juez limitan la generalización; no hubo una segunda revisión independiente.

Las menciones históricas a revisión pendiente o corpus excluido describen su fecha
original: no se reescriben archivos con manifiestos. La declaración humana posterior
está registrada en la guía actual. No cambia etiquetas ni resultados históricos.

## Controles finales y publicación

253 tests aprobados, sin omisiones, con red bloqueada (Python 3.13.2); pip check
sin incompatibilidades. Siete comandos README offline ejecutados en otro directorio;
12 comandos CLI parseados sin invocar proveedores. Ver detalle actualizado de
[hashes, enlaces, filtros y secretos](documentation-validation.json).

`.gitattributes` conserva bytes de corpus y snapshots con manifiestos. El antiguo
árbol `docs/benchmarks/` usa conversión de fin de línea; su copia protegida en
`docs/academic/sprint64/sprint5b-evidence/` preserva los bytes originales verificables.

No se detectaron bloqueantes P0. P1: completitud de juicios y cobertura limitada
frente a prompt injection; se documentan, sin cambiar validadores ni reabrir APIs.
P2: transitivas no completamente fijadas y persistencia sin garantía exactly-once.
La revisión de secretos cubre archivos previstos, no garantiza todo el historial Git.

Solo queda publicar manualmente el [listado exacto](final-commit-files.txt) siguiendo
los [comandos y controles de staging](commit-preparation.md). No incluir `.env`,
índices, entornos ni checkpoints completos. No se requieren cambios funcionales.
