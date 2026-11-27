# Sprint 5B — Hotfix de validación del juez

Fecha: 2026-11-26. Base: implementación local de Sprint 5B, 220 tests.
Resultado: **235 tests offline aprobados** y `pip check` sin dependencias rotas.
Sin inferencia real, commits, push, cambios del producto, corpus o golden.

La suite completa pasó en staging y en la última ejecución del repositorio.
Dos ejecuciones intermedias del repositorio fallaron en tests previos de Chroma:
`test_mismatch_before_embedding_and_explicit_rebuild_is_scoped` (lector HNSW,
Nothing found on disk) y `test_original_evidence_lexical_and_fake_hybrid`
(WinError 32 al limpiar chroma.sqlite3 temporal). El primero pasó aislado y la
última suite aprobó los 235 tests. No se modificaron esos tests ni persistencia;
la causa exacta de esas intermitencias queda fuera de este hotfix.

## Evidencia y reproducción

Se inspeccionaron checkpoint.json, report.json y summary.md de
`data/evaluation-reports/sprint5b-smoke-google/`. Generador y juez:
`gemini-3.5-flash-lite`; hybrid, structure-aware, top_k=3, candidate_k=20,
RRF=60, embeddings 768 dimensiones y **remote-count-v1**.

Los hashes de judging.py, generation_evaluation.py, generation.py y los tres
prompts coinciden con los registrados en ese checkpoint. Se reconstruyó el
contexto completo desde su retrieval guardado y se ejecutaron ambos validadores
con las respuestas originales, sin tocar los textos del juez. Ambos fallan
igual que en el smoke. El reporte local del análisis está en
`data/evaluation-reports/sprint5b-hotfix-replay/audit.json`.

Las respuestas originales también se preservan como strings íntegros, con sus
hashes, en `tests/fixtures/judge-smoke-hr03-v1.json`. La fixture usa el extracto
mínimo ya presente en golden y distractores sintéticos para aislar la validación;
no copia documentos completos del corpus. SHA-256 de los strings originales
(codificación UTF-8, sin reformatear su JSON interno):

- Grounding: `a6282e1fdf843dcb78514ea14c09b1c3df7943b1dda6770118fdb98cb5f84336`.
- Coverage: `32b1e3e4da3fcc31c805da08b700a01fafbd8b707e5893276e9d4acdccf4a320`.

## Causa de grounding_validation

El output es válido para el esquema Pydantic. El juez identifica una afirmación
supported, con el quote correcto `- Matrimonio: 10 días corridos.`. Sin embargo,
devuelve tres elementos en claims[0].citations: la cita real y dos chunks
recuperados que el generador nunca citó. El conjunto requerido tiene un solo ID.
La igualdad de conjuntos falla. No es un problema de groundedness de la afirmación
ni un motivo para filtrar automáticamente los IDs extra.

Diagnóstico nuevo: `citation_id_set_mismatch`, ruta `claims[0].citations`.
El prompt v1 ya prohibía IDs fuera de los citados: hubo incumplimiento del
contrato por el juez. No se puede demostrar qué formulación causó esa decisión.
V2 refuerza la distinción con nombres de campos y un ejemplo de tres recuperados
frente a uno citado. evidence puede usar todo el contexto; citations, solo los
IDs de referencias efectivamente utilizadas por el generador.

## Causa de coverage_validation y clasificación omitted

El output también pasa el esquema Pydantic. reference_quote es correcto, pero
evidence[0].quote contiene `d\u0033as`. JSON decodifica `\u0033` como **3**,
por lo que queda `d3as`, que no existe en la evidencia original `días`.
Este es el punto exacto del rechazo: `golden_quote_mismatch`, ruta
`units[0].evidence[0].quote`. expected_information también contiene `duraci3n`
y `d3as`, pero ese campo es una paráfrasis y no dispara la comparación textual.
No se normaliza, corrige ni sustituye ninguna salida para hacerla pasar.

El texto incorrecto ya está en el string crudo devuelto por el proveedor,
antes de decodificar el JSON interior. No es un fallo de lectura UTF-8 ni una
conversión local de una vocal acentuada a un dígito.

El juez marca omitted y afirma que no recibió la respuesta. La reconstrucción
del payload v1, usando código y datos con hashes coincidentes, incluye la
respuesta completa en `untrusted_data.answer`, con `10 días corridos`. El
roundtrip JSON/UTF-8 la conserva. GoogleJudge pasa ese payload como contents,
sin transformarlo; una prueba de SDK simulado verifica este trayecto en v2.
No se encontró una omisión en el armado de la aplicación.

**Límite de la evidencia:** el checkpoint v1 no guardó el request del juez ni
existe aquí captura HTTP original. La reconstrucción no demuestra qué recibió
el servidor histórico. Tampoco permite atribuir con certeza la afirmación falsa
del juez a una frase concreta del prompt o a una falla interna del modelo.
El v1 hablaba de generated answer sin nombrar su clave `answer`; eso motiva
el enlace explícito a `untrusted_data.generated_answer` en v2, sin afirmar que
esa ambigüedad sea la causa probada.

Omitted es un error semántico adicional: por sí solo no viola el esquema.
Con quotes exactos, esa clasificación podría pasar validación sintáctica aunque
estuviese equivocada. El piloto y la revisión humana siguen siendo necesarios;
no se inventa un score ni se usa coincidencia de substrings para decidir entailment.

## Cambio acotado

- `judging.py`: nombres de entrada explícitos `generated_answer`,
  `retrieved_context` y `generator_cited_chunk_ids`; descripciones del esquema;
  códigos/rutas de validación generados localmente, sin valores de entrada ni
  mensajes libres del proveedor. Se conserva strict=True, extra=forbid, todos
  los campos requeridos y todas las restricciones de evidencia.
- Nuevos `grounding-judge-v2.md` y `coverage-judge-v2.md`. V1 queda intacto.
- `generation_evaluation.py`: antes de llamar al juez persiste el payload exacto,
  prompt_version, payload_sha256 y schema_sha256 como etapa `*_request` del
  checkpoint y en judge_requests del reporte. El SDK recibe ese mismo string.
  El registro es entrada de aplicación, no prueba de recepción en el servidor.
- `judge_pilot.py`: cuatro casos sintéticos, preparación offline por defecto;
  ejecución real solo con modelo explícito y --allow-api. No usa generador,
  retriever ni embeddings.
- Tests: 15 nuevos, fixture original y ajuste de aserciones de claves en la
  suite previa. README conciso y actualización de ADR-006.

El cambio de identidad/prompts requiere un run nuevo. No usar --resume sobre el
smoke original: no se migran sus outputs ni se recalculan puntuaciones como si
el juez hubiese devuelto otras respuestas.

## Piloto preparado

Política sintética con dos hechos: licencia de diez días y aviso de cinco días.
No amplía ni modifica el corpus o el golden productivos.

| Caso | Respuesta preparada | Groundedness esperado | Coverage esperado |
|---|---|---:|---:|
| correct | Ambos hechos correctos | 2/2 | 2/2 |
| contradicted | Veinte días de licencia, aviso correcto | 1/2 | 1/2 |
| partially_grounded | Licencia correcta y bono no documentado; omite aviso | 1/2 | 1/2 |
| incomplete | Solo duración correcta | 1/1 | 1/2 |

Son **expectativas manuales**, no medidas del modelo. El artefacto preparado
`data/evaluation-reports/sprint5b-judge-pilot-prepared/pilot.json` deja measured
vacío. Una futura ejecución del piloto implica hasta **8 llamadas al juez**
(grounding + coverage × 4), cero generaciones y cero embeddings. Los resultados
válidos se calculan en Python; los errores se conservan, sin scores artificiales.

## Comandos

Desde `C:\Users\Matias\henry\nubbix-assist`, usando la `.venv`. Directorios de salida
nuevos por ejecución. Estos comandos son offline:

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -p test_judge_hotfix.py -v
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
.\.venv\Scripts\python.exe -m pip check
.\.venv\Scripts\python.exe -m nubbix_assist.judge_pilot
.\.venv\Scripts\python.exe -m nubbix_assist.generation_evaluation --backend google --modes hybrid --question-ids HR03 OO01 --token-policy remote-count-v1 --estimate-only
```

Comando exacto para **futuro smoke autorizado**, no ejecutado durante el hotfix.
Usa la política de tokens del manifiesto original; omitirla provocaría otra
identidad de índice. Máximos: dos generaciones, dos embeddings de consulta,
dos count_tokens y tres solicitudes al juez; sin reintentos ni embeddings de
documentos. El directorio incluye UUID para no sobrescribir ningún run anterior.

```powershell
$smokeOutput = 'data/evaluation-reports/sprint5b-smoke-google-v2-' + [guid]::NewGuid().ToString('N')
.\.venv\Scripts\python.exe -m nubbix_assist.generation_evaluation --backend google --generator-model gemini-3.5-flash-lite --judge-model gemini-3.5-flash-lite --modes hybrid --question-ids HR03 OO01 --top-k 3 --candidate-k 20 --rrf-k 60 --dimensions 768 --token-policy remote-count-v1 --index-dir data/indexes/chroma --max-attempts 1 --allow-api --output $smokeOutput
```

Piloto real **solo tras autorización**, independiente del smoke:

```powershell
.\.venv\Scripts\python.exe -m nubbix_assist.judge_pilot --judge-model gemini-3.5-flash-lite --allow-api
```

Pendiente: observar si v2 mejora el comportamiento del mismo juez y revisar
manualmente descomposición, etiquetas y citas. Las pruebas offline demuestran
contratos, serialización y diagnóstico, no una mejora real del modelo.
