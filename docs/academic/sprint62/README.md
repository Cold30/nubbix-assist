# Sprint 6.2 — preparación de cumplimiento académico

Base: `02ad22ead10579df779ed5db609b5dce28a028ab`. Fecha: 2026-11-28.
Correcciones locales, sin commits, staging, push ni llamadas API reales.
Los archivos de esta carpeta quedan listos para versionar; no se publica el corpus.

## Cambios y alcance

- `generation_evaluation --strategy fixed_size|structure_aware`; default preservado:
  `structure_aware`. La estrategia llega a chunks, preflight, manifiesto, retriever,
  identidad y títulos del reporte. Modelos, prompts, métricas y validaciones no cambian.
- `scripts/sprint62_benchmark.py` prepara una corrida nueva de Fixed-size + Hybrid
  y reutiliza únicamente vectores de consulta validados. Conserva las primitivas de
  limiter, journal, transporte y liberación explícita del controlador histórico de 5B.
- No se importan rankings, respuestas o juicios de Structure-aware. Los 30 rankings
  Fixed-size se calculan de nuevo contra una copia temporal del índice existente.
  Chroma puede escribir al abrir: las verificaciones también usan copias temporales.
- `scripts/sprint62_artifacts.py` genera etiquetas por estrategia y un suplemento
  de recall clásico a partir del reporte histórico de Sprint 5A, sin modificarlo.

## Corrida preparada, todavía sin generación ni juicios

Directorio local ignorado por Git:
`data/evaluation-reports/sprint62-fixed-hybrid-prepared-20261128/`.

Identidad: `c3e71c00d3da5bb912f5c12b38ab7c2b0888a1522d722589150847a7db5d6026`.
Hay 30 embeddings importados y 30 retrievals nuevos. No hay generaciones ni juicios
reales; `complete=false` representa trabajo pendiente, no un resultado de calidad.
Los reportes preparados contienen métricas no disponibles y etapas `PendingStage`.

Configuración: 30 preguntas del golden intacto, Fixed-size 80 palabras/overlap 16,
Hybrid, top_k=3, candidate_k=20, RRF=60, contexto 5 chunks/24.000 caracteres.
Generador y juez: `gemini-3.5-flash-lite`, temperaturas 1.0/0.0, máximos 4096/8192,
timeout 60 s. Prompts `rag-v1`, `grounding-judge-v2`, `coverage-judge-v2`.
Embeddings: `gemini-embedding-001`, 768 dimensiones, L2, `remote-count-v1`.

### Importación explícita de embeddings

Fuente local: `C:\Users\Matias\Documents\ChatGPT\AI Engineering Lab\work\nubbix-assist-sprint5b-recovery-2026-11-27\checkpoint.json`.
SHA-256 registrado previamente en `docs/benchmarks/verification.json`:
`c6b0d96acd2b92df749a178be64d8e3138394822a87f95ac92f6fe35ba22484c`.

Se comprueban el hash del archivo, el hash interno del estado, snapshot/hash del
golden, lista y texto exactos de preguntas, identidad completa de embeddings
(modelo, tareas, normalización, dimensiones, políticas y límites), implementación
de embeddings sin cambios, presencia de cada vector, valores finitos y norma L2.
La identidad nueva registra procedencia, hash de cada pregunta/vector y del conjunto
de registros importados. Cambiar chunking no cambia el embedding de la pregunta.
La reutilización no presupone compatibilidad de las respuestas del experimento.

### Presupuesto de llamadas nuevas

| Operación | Cota sin reintentos |
|---|---:|
| Embeddings de consulta/documentos y conteos remotos | 0 |
| Generaciones | 30 |
| Grounding | 30 |
| Coverage | 27 |
| Total máximo de la primera pasada | **87** |

Si se obtienen 27 respuestas y tres abstenciones, son **84** llamadas: 30+27+27.
Esto es condicional, no un resultado medido. Fallos/abstenciones pueden reducir
llamadas; cada recuperación explícita puede aumentarlas. Cada tanda tiene una cota
independiente `--max-calls`; no hay retries automáticos del controlador.
Sin importación serían hasta 60 llamadas adicionales de embeddings/conteo; ese
fallback no está habilitado en esta corrida: una falta de caché bloquea la ejecución.

### Ejecución real — solo cuando el usuario decida consumir API

Desde PowerShell, sin cambiar código/dependencias antes de ejecutar:

```powershell
Set-Location 'C:\Users\Matias\henry\nubbix-assist'
$repo = (Get-Location).Path
$run = Join-Path $repo 'data\evaluation-reports\sprint62-fixed-hybrid-prepared-20261128'
& .\.venv\Scripts\python.exe -B scripts\sprint62_benchmark.py verify --repo $repo --output $run
# Hasta 87 intentos nuevos; generador y juez comparten el limiter de 10 RPM.
& .\.venv\Scripts\python.exe -B scripts\sprint62_benchmark.py run --repo $repo --output $run --rpm-limit 10 --max-calls 87 --allow-api
```

El controlador comparte un limiter monotónico con intervalo mínimo de seis segundos,
espacia conservadoramente desde la terminación y conserva un gate entre procesos.
Registra cada reserva y cada inicio de transporte. Un presupuesto de 87 no incluye
futuros reintentos liberados explícitamente. `run` devuelve 2 si falta trabajo o hay
errores; 0 solo cuando no quedan errores ni intentos inciertos.
No usar el runner genérico para reanudar esta corrida: tiene procedencia adicional
y requiere el controlador para conservar cuota, journal y validaciones del plan.

### Recuperación

1. Revisar `status.json`, `report.json`, `checkpoint.json` y `attempts.jsonl`.
2. Ante HTTP 429, la tanda se detiene y guarda el error. No hace llamadas posteriores.
   Esperar hasta el `not_before` persistido: máximo entre Retry-After y 60 segundos.
   El header admite segundos o fecha HTTP. El gate bloquea tandas prematuras.
3. Para un error 429 guardado, liberar solamente su etapa exacta; se archiva el
   registro anterior con hash antes de retirarlo del checkpoint. Ejemplo, únicamente
   si el error real registrado corresponde a esa etapa:

```powershell
& .\.venv\Scripts\python.exe -B scripts\sprint62_benchmark.py release --repo $repo --output $run --stage 'hybrid/HR01/generation'
& .\.venv\Scripts\python.exe -B scripts\sprint62_benchmark.py run --repo $repo --output $run --rpm-limit 10 --max-calls 10 --allow-api
```

4. Si solo se agotó el presupuesto de la tanda, repetir `run` sin liberar nada:
   reutiliza éxitos. Un error terminal sigue guardado hasta liberación explícita.
   También se permite liberar raws rechazados por validación, conservando archivo;
   no se modifican los validadores ni se normalizan citas para forzar aceptación.
5. Un intento `started` sin `finished` bloquea nuevas llamadas. Revisar el journal y
   el checkpoint antes de resolverlo manualmente. Una muerte abrupta puede dejar
   `.recovery.lock`: confirmar que no existe un proceso activo antes de retirarlo.
   No hay garantía exactly-once ante una respuesta remota no persistida.

### Reproducir preparación offline

Usar otro directorio nuevo; un destino existente se rechaza:

```powershell
$source = 'C:\Users\Matias\Documents\ChatGPT\AI Engineering Lab\work\nubbix-assist-sprint5b-recovery-2026-11-27\checkpoint.json'
& .\.venv\Scripts\python.exe -B scripts\sprint62_benchmark.py prepare --repo $repo --output (Join-Path $repo 'data\evaluation-reports\sprint62-fixed-hybrid-otra-preparacion') --source $source --source-sha256 c6b0d96acd2b92df749a178be64d8e3138394822a87f95ac92f6fe35ba22484c
```

`prepare` y `verify` no construyen clientes Google ni llaman APIs.

## Etiquetas y recall

`expected-chunks-v1.json` contiene las 30 preguntas por cada estrategia, hashes del
golden/corpus, manifiestos de los índices, IDs/offsets/hashes de chunks y mapeos de
las evidencias. No contiene vectores ni nuevos textos del corpus.

- `complete_chunk_ids`: cada chunk contiene la evidencia completa individualmente.
- `partial_chunk_ids`: intersecciones positivas que no bastan por sí solas.
- `requires_union`: ninguna contención individual; los fragmentos deben combinarse.
  Los fragmentos exportados son contribuyentes, no una enumeración de conjuntos mínimos.
- `relevant_chunk_ids`: unión de IDs con cualquier intersección positiva con las
  evidencias obligatorias; es la definición explícita para el recall clásico adicional.

Todas las unidades pueden reconstruirse con ambos snapshots. Fixed-size requiere
unión para alguna unidad de HR06, IT08, FI08 y MX03. El golden original no cambia.
Los manifiestos exportados coinciden con ambos índices existentes y con Sprint 5A.

El recall original mide unidades de evidencia reconstruidas / unidades obligatorias.
El suplemento `sprint5a-classical-recall.json` mide IDs relevantes distintos recuperados
/ todos los IDs relevantes, contando también los fragmentos parciales. Abstenciones:
null, fuera de las medias; mismos 27 casos respondibles y k=1/3/5 históricos.
No combinar este recall con la precisión original para calcular F1: emplean criterios
de relevancia diferentes. Tampoco sustituye ni corrige los resultados históricos.

| Hybrid, macro sobre 27 preguntas | Recall evidencia@3 histórico | Recall clásico IDs@3 calculado offline |
|---|---:|---:|
| Fixed-size | 0.962963 | 0.916667 |
| Structure-aware | 1.000000 | 1.000000 |

Reproducción de artefactos en un directorio nuevo:

```powershell
& .\.venv\Scripts\python.exe -B scripts\sprint62_artifacts.py --repo $repo --output (Join-Path $repo 'data\processed\sprint62-labels-reproduction') --historical-report (Join-Path $repo 'data\evaluation-reports\20261123T050616Z-8cdf5d46\report.json') --historical-sha256 0044c8f998f82c93f11ead9bf356689e2e46b4761236ac442b9c27080cfad290
```

## Corpus: inclusión preparada, pendiente de permisos

La regla activa que excluye los tres originales es `.gitignore:25`, `/data/corpus/*`.
La excepción en línea 26 solo permite `README.md`; no permite los tres documentos.
`corpus-inclusion.patch` añade únicamente tres excepciones de nombres explícitos.
**El parche no se aplicó.** Los originales siguen ignorados y fuera del staging.
Los hashes raw y Unicode LF coinciden entre sí y con el golden:

| Archivo | SHA-256 |
|---|---|
| hr_policies.md | `1233f34807badbc12fe2666fc3dbb44331fdb56e662fd8bfec9619a1315c78ee` |
| it_manual.md | `65f92df2e93fdb1777c4c1f8fa74b90e5af777e558cb861d5248ad2204bf2777` |
| finance_processes.md | `b8d558ced1f16eb5138f3609488edfb27ac83fa01e70a2764b47ba116f90ae99` |

Tras confirmación expresa de permisos: revisar/aplicar el parche con
`git apply --unidiff-zero docs/academic/sprint62/corpus-inclusion.patch`, volver a verificar
hashes y agregar únicamente los tres archivos autorizados. No se autoriza redistribuir
otros datos, índices, reportes completos, vectores ni `.env`.

## Compatibilidad y pendientes

El hash de `generation_evaluation.py` cambia; la identidad experimental nueva también.
El CLI nuevo y el controlador histórico rechazarán reanudar checkpoints 5B con esa
implementación. No se deben actualizar sus hashes ni forzar el resume. Los resultados
históricos se conservan como evidencia; sus raws pueden revisarse offline.
Los índices siguen compatibles: su identidad depende de corpus/chunks/representación
y embeddings, no del hash del evaluador. La importación de queries verifica por
separado la implementación de embeddings intacta y registra la nueva procedencia.

Validación offline: 253 tests aprobados, cero fallos/omisiones, con sockets bloqueados;
incluye ambas estrategias, defaults, resume incompatible, importación y rechazos,
limiter compartido, 429/Retry-After, archivos de recuperación, dos tandas simuladas
y detección de alteración de cachés. Ver `validation.json` para integridad y controles.

Pendiente: ejecutar el benchmark real y analizarlo; cerrar la comparación de generación
entre chunkings y decisión final del README; confirmar permisos del corpus y verificar
acceso público al commit de entrega. También siguen pendientes la declaración detallada
del uso de IA y una revisión humana acreditada del golden. No se inventó una revisión.
Sprint 5B conserva **107/108 juicios válidos y complete=false**, sin reparación.
