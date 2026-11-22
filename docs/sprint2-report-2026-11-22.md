# Sprint 2 — Informe verificable, 2026-11-22

## 1. Veredicto

**READY WITH WARNINGS**: contrato intercambiable, adaptador Google implementado,
Chroma persistente y consultas vectoriales validados offline. La integración
Google real, su disponibilidad en la cuenta y la garantía de límite/truncamiento
del servicio aún requieren la prueba explícitamente autorizada. No se afirma
calidad semántica del fake ni aprobación de la integración real.

Repositorio: `C:\Users\Matias\henry\nubbix-assist`, `main`, base inspeccionada
`86f2cb4`. Estado inicial: eliminación preexistente de `data/corpus/README.md`,
conservada sin restaurar ni eliminar otros cambios. Se verificaron de nuevo los
26 tests previos y las implementaciones de modelos/chunkers/corpus/inspección.
No se modificaron `models.py`, `chunking.py`, `corpus.py`, `inspect_chunks.py`,
`__init__.py`, tests de Sprint 1 ni los tres documentos originales.

## 2. Arquitectura implementada

```text
CLI -> IndexingService -> load_corpus + chunkers v2
                       -> representación source/domain/context v1
                       -> EmbeddingProvider (Protocol)
                          GoogleEmbeddingProvider / FakeEmbeddingProvider
                       -> VectorStore (Protocol)
                          ChromaVectorStore / PersistentClient
```

`prepare` determina chunks, texto final y manifiesto; `index` comprueba
compatibilidad antes de gastar API, genera/valida vectores y verifica persistencia;
`query` comprueba la misma identidad antes de embeber la pregunta. Chroma recibe
vectores explícitos; `documents` conserva evidencia normalizada del Sprint 1.

## 3. Archivos creados y modificados

| Estado | Archivo | Propósito |
| --- | --- | --- |
| Nuevo | `src/nubbix_assist/embeddings.py` | Configuración inmutable, contrato, validaciones, Google/fake, normalización y errores seguros |
| Nuevo | `src/nubbix_assist/index_schema.py` | Enriquecimiento, metadatos reversibles, hash de registros y manifiesto |
| Nuevo | `src/nubbix_assist/vector_store.py` | Chroma persistente, aislamiento, reconstrucción explícita y resultados trazables |
| Nuevo | `src/nubbix_assist/indexing.py` | Orquestación de ingesta y consulta |
| Nuevo | `src/nubbix_assist/cli.py` | Indexar, inspeccionar, consultar y smoke explícito |
| Nuevo | `tests/test_sprint2.py` | Contratos SDK simulados, Chroma real temporal y bloqueo de red |
| Nuevo | `.env.example` | Nombre de credencial sin valor |
| Nuevo | `docs/ADR-002-embeddings-vector-store.md` | Decisiones, fuentes, restricciones y alternativas |
| Nuevo | Este informe | Evidencia y límites de validación |
| Modificado | `pyproject.toml` | Dependencias directas fijadas y entrypoint `nubbix-assist` |
| Modificado | `README.md` | Instalación, entorno, comandos y límites |
| Modificado | `docs/decisions.md` | Registrar ADR-002 y próximas decisiones |

## 4. Decisiones técnicas

- **Google Developer API**, `gemini-embedding-001`, 768 dimensiones, tareas
  `RETRIEVAL_DOCUMENT`/`RETRIEVAL_QUERY`, sin cambiar de modelo silenciosamente.
  Compatibilidad contrastada en documentación oficial y contratos del SDK instalado.
- **Normalización L2 v1** explícita para dimensiones reducidas de 001, como indica
  Google; consultas y documentos reciben la misma transformación. Distancia coseno.
- **Evidencia y representación separadas** sin duplicar campos de `Chunk`.
  Enriquecimiento determinista con ruta, dominio y `context_text`; se persiste
  su hash junto con evidencia y metadatos completos de procedencia.
- **Dos colecciones v2**, con manifiesto completo y estado `building/ready`.
  Rechazo de corpus/configuración incompatible, verificación de integridad
  documental y reuso idempotente sin regenerar embeddings.
- **Palabras conservadas** para mantener los IDs y comparación del Sprint 1.
  No hay tokenizer oficial universalmente compatible con conteo de 001. Se
  implementa presupuesto conservador de 1.024 bytes del texto final y modo remoto
  estricto opcional; no se presentan bytes como tokens. La ausencia de truncamiento
  remoto no está certificada por esta validación offline.
- **Una entrada por petición**, timeout30s y un intento; menos ambigüedad de
  respuestas/batches y consumo explícito. Futuras mejoras de throughput quedan fuera.

Justificación y fuentes oficiales completas: [ADR-002](ADR-002-embeddings-vector-store.md).

## 5. Instalación y comandos exactos

Desde el repositorio en PowerShell:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -e .
$env:PYTHONPATH = (Join-Path $PWD 'src')
python -B -m unittest discover -s tests -v
```

Configurar `GEMINI_API_KEY` en el entorno local antes de comandos Google. No
incluir la clave en comandos guardados, Git ni mensajes. `.env` no se carga
automáticamente. Los siguientes index/query consumen API cuando se ejecuten:

```powershell
python -m nubbix_assist.cli index --strategy fixed_size
python -m nubbix_assist.cli index --strategy structure_aware
python -m nubbix_assist.cli index --strategy both
python -m nubbix_assist.cli inspect
python -m nubbix_assist.cli query "¿Cuántos días corresponden por matrimonio?" --strategy structure_aware --top-k 3
```

Índices por defecto: `data/indexes/chroma`, ignorado por Git. Rutas alternativas
se configuran antes del subcomando con `--corpus-dir` y `--index-dir`. Cambios
incompatibles requieren `index --strategy ... --rebuild` explícito. Mantener
distintos directorios si se quiere conservar experimentos previos.

Demo completamente local:

```powershell
python -m nubbix_assist.cli --provider fake --index-dir data/indexes/demo index --strategy both
python -m nubbix_assist.cli --provider fake --index-dir data/indexes/demo query "matrimonio" --top-k 3
```

Smoke Google **preparado pero no ejecutado**:

```powershell
python -m nubbix_assist.cli smoke-google --allow-api
```

Usa índice temporal, genera 18 embeddings de documentos y 1 de consulta; requiere
que el top3 incluya evidencia HR original `Matrimonio: 10 días corridos.`. Es una
comprobación funcional limitada, no evaluación de retrieval ni groundedness.

## 6. Tests ejecutados

Ambiente de validación aislado bajo
`AI Engineering Lab/.sprint2-20261122/.venv`, Python3.12.1, Google SDK3.6.1,
Chroma1.5.9. No se alteró el Python global ni se creó un índice de desarrollo.

Comandos efectivamente utilizados en preparación (desde AI Engineering Lab):

```powershell
.sprint2-20261122/.venv/Scripts/python.exe -m pip install chromadb google-genai
.sprint2-20261122/.venv/Scripts/python.exe -m pip install -e .sprint2-20261122
$env:PYTHONPATH = '.sprint2-20261122/src'
$env:NUBBIX_CORPUS_DIR = 'C:\Users\Matias\henry\nubbix-assist\data\corpus'
$env:PYTHONDONTWRITEBYTECODE = '1'
.sprint2-20261122/.venv/Scripts/python.exe -B -m unittest discover -s .sprint2-20261122/tests -q
.sprint2-20261122/.venv/Scripts/python.exe -m pip check
.sprint2-20261122/.venv/Scripts/nubbix-assist.exe --help
```

Después de aplicar se verificó también desde el repositorio destino con
`PYTHONPATH=src`, el mismo intérprete aislado y `unittest discover -s tests`.

- Baseline Sprint1: **26 aprobados, 0 fallidos, 0 omitidos**.
- Primera corrida ampliada: 48 ejecutados, 46 aprobados y 2 errores de harness
  (mock de clase usado con isinstance y alteración de Chroma sin vector explícito).
  Se corrigieron; esta última también confirma que Chroma no auto-embebe.
- Corrida final: **48 aprobados, 0 fallidos, 0 omitidos**; **22 tests nuevos**.
- `pip check`: **No broken requirements found**. Instalación editable y entrypoint
  funcionan. Hay una advertencia upstream de Chroma sobre configuración legacy
  de embedding function al reabrir; se comprobó `embedding_function=None` y no se
  descargaron modelos ni se hicieron requests.

Cobertura: tareas/dimensiones del SDK real con respuestas mock, construcción de
cliente real con clave ficticia sin HTTP, errores sanitizados, respuesta inválida,
NaN/inf/cero, límites, normalización, persistencia/reapertura en otro proceso,
colecciones aisladas, idempotencia sin llamada a provider, incompatibilidades,
reconstrucción explícita y preservación ante fallo previo a escritura,
integridad de evidencia, CLI y corpus intacto. Sockets bloqueados en los tests de
Sprint2; el subproceso de reapertura también bloquea conexiones.

## 7. Estado de persistencia y resultados

Chroma **real**, no mock, guardó SQLite y segmentos en directorios temporales y
recuperó evidencia tras cerrar/reabrir y desde otro proceso. No se dejaron
colecciones fake en `data/indexes/chroma`, ni se generaron embeddings Google.

| Estrategia | HR | IT | Finance | Total | Máximo texto enriquecido |
| --- | ---: | ---: | ---: | ---: | ---: |
| Fixed-size v2 80/16 | 7 | 7 | 7 | 21 | 807 bytes UTF-8 |
| Structure-aware v2 | 6 | 6 | 6 | 18 | 725 bytes UTF-8 |

Hashes de bytes originales antes/después, iguales:

| Archivo | SHA-256 |
| --- | --- |
| hr_policies.md | `1233f34807badbc12fe2666fc3dbb44331fdb56e662fd8bfec9619a1315c78ee` |
| it_manual.md | `65f92df2e93fdb1777c4c1f8fa74b90e5af777e558cb861d5248ad2204bf2777` |
| finance_processes.md | `b8d558ced1f16eb5138f3609488edfb27ac83fa01e70a2764b47ba116f90ae99` |

## 8. Límites de validación

No se ejecutaron embeddings, conteo ni smoke contra Google; no se verificaron
clave, cuota, facturación, latencia, calidad semántica, dimensión real recibida
ni truncamiento del servicio. Documentación y contratos SDK no sustituyen esa
prueba. No se promete que el modelo esté habilitado para la cuenta.
El fake no produce métricas semánticas. Ninguna estrategia es ganadora.

## 9. Riesgos y pendientes

- Autorizar smoke y revisar permisos de envío del corpus antes de la API real.
- Resolver conteo exacto del modelo si se amplía corpus; el guard de bytes es
  conservador y puede rechazar textos válidos, sin garantía certificada de tokens.
- Rebuild no es transacción atómica; un fallo durante escritura deja `building`
  y exige reconstrucción explícita. Un escritor por ruta; sin locking distribuido.
- Reapertura verifica el índice completo: costo lineal aceptable para39 chunks,
  pendiente optimizar al crecer. No se valida corrupción finita de cada vector.
- Solo versiones directas fijadas; un lock multiplataforma transitivo queda pendiente.
- Las rutas fuera de `data/indexes/` u otras carpetas ignoradas requieren exclusión
  propia. Los índices contienen texto local privado y no deben publicarse.

## 10. Preparación para Sprint 3

Contrato de evidencia, IDs estables, metadatos reversibles y colecciones separadas
permiten añadir búsqueda léxica y fusión sin reescribir los chunkers. Compartir
corpus/configuración y `top_k` en futuros experimentos. La validación real de
Google sigue pendiente antes de evaluar calidad. No se implementaron BM25, RRF,
reranking, LLM, golden dataset, groundedness ni interfaz web. No se crearon
commits, push ni PRs.
