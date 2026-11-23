# nubbix-assist

Proyecto Integrador M2 de AI Engineering de SoyHenry: asistente de documentación interna con RAG.

## Estado

Sprint 4 implementado: generación RAG con Gemini, salida Pydantic, contexto
trazable, citas verificadas por Python y abstenciones. Reutiliza recuperación
`semantic`, `lexical` (BM25) e `hybrid` (RRF) sobre ambas estrategias.
**102 tests offline aprobados; integración generativa real pendiente del smoke
autorizado**. El mejor método sigue pendiente del golden dataset. Ver
[informe Sprint 4](docs/sprint4-report-2026-11-23.md).

## Uso local

Python 3.11 o superior (validado en Windows con 3.12.1). Desde la raíz del repo
en PowerShell; dependencias directas fijadas: `google-genai==3.6.1`, `chromadb==1.5.9`
y `python-dotenv==1.2.4`, más `pydantic==2.14.4`:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -e .
$env:PYTHONPATH = (Join-Path $PWD 'src')
python -m unittest discover -s tests -v
python -m nubbix_assist.inspect_chunks
```

## Indexación y consulta

Para desarrollo local, copiar la plantilla y completar `GEMINI_API_KEY` en `.env`
con un editor local, sin compartir ni versionar su valor:

```powershell
Copy-Item .env.example .env
```

La CLI carga automáticamente **solo `.env` en la raíz de este checkout `src/`**,
identificada desde la ubicación del paquete y `pyproject.toml`, tanto con
`python -m nubbix_assist.cli` como con `nubbix-assist` instalado editable. No busca
en el directorio de trabajo ni en carpetas superiores. Las variables ya presentes
en el entorno tienen prioridad (`override=False`), incluso si están vacías.
Si `.env` no existe, la ejecución continúa normalmente. En CI/producción se pueden
inyectar las variables mediante el entorno; una instalación wheel no busca `.env`
automáticamente. También se puede desactivar la carga con `PYTHON_DOTENV_DISABLED=1`.
La carga ocurre en el bootstrap del CLI, sin efectos al importar el paquete ni
cambios al proveedor de embeddings. `.env` está ignorado por Git;
`.env.example` contiene la plantilla sin credenciales. No se imprimen secretos.

Los comandos con Google **envían texto y consumen cuota**:

```powershell
python -m nubbix_assist.cli index --strategy fixed_size
python -m nubbix_assist.cli index --strategy structure_aware
python -m nubbix_assist.cli index --strategy both
python -m nubbix_assist.cli inspect
python -m nubbix_assist.cli query "¿Cuántos días corresponden por matrimonio?" --strategy structure_aware --top-k 3
```

`inspect` no requiere credenciales ni llama APIs. `nubbix-assist` ofrece la misma
CLI tras instalar. Opciones globales antes del subcomando: `--corpus-dir`,
`--index-dir` (default `data/indexes/chroma`), `--dimensions` (default 768),
`--provider google|fake` y `--token-policy`. `index`/`query` aceptan `--size-words`
y `--overlap-words` para fixed-size. Las dos colecciones incluyen estrategia y v2;
su manifiesto rechaza cambios de corpus/configuración. `index --rebuild` reemplaza
solo las colecciones seleccionadas, después de validar todos los embeddings.

Prueba local sin API ni credenciales, en una ruta separada:

```powershell
python -m nubbix_assist.cli --provider fake --index-dir data/indexes/demo index --strategy both
python -m nubbix_assist.cli --provider fake --index-dir data/indexes/demo query "matrimonio" --top-k 3
```

El fake es un hash léxico determinista para tests, sin calidad semántica certificada.
La consulta muestra ID, fuente, encabezados, posiciones, evidencia, rank y distancia
coseno; **la distancia no es una probabilidad**. Los vectores Google/fake se
normalizan L2 explícitamente, con transformación registrada en el manifiesto.

Smoke real opcional, **no ejecutado**: requiere autorización explícita y usa un
índice temporal, 18 embeddings de documentos y 1 de consulta, sin reintentos
automáticos. Comprueba evidencia HR original en top 3:

```powershell
python -m nubbix_assist.cli smoke-google --allow-api
```

Límites: `gemini-embedding-001` admite 2.048 tokens. El presupuesto local inicial
de 1.024 bytes UTF-8 del texto enriquecido es una precaución, **no un conteo exacto
ni garantía certificada de tokens**. `--token-policy remote-count-v1` pide conteo
oficial para el mismo modelo y falla si no está soportado, sin fallback a otro
tokenizer. No se usa `auto_truncate`, que el SDK reserva para Vertex. La garantía
de no truncamiento del servicio real sigue pendiente; no se validó con una llamada
pagada. Se mantienen ventanas por palabras para no invalidar el baseline.
Ver [ADR-002](docs/ADR-002-embeddings-vector-store.md) y
[informe Sprint 2](docs/sprint2-report-2026-11-22.md).

En `python -m nubbix_assist.inspect_chunks`, `--corpus-dir` permite otra ubicación
y `--show-chunks` incluye texto y metadatos
en JSON para revisión local; sin esa opción solo se imprimen conteos y hashes.
Para guardar resultados, usar `data/processed/` (ignorado por Git) y UTF-8.

## Retrieval de Sprint 3

`query --mode semantic|lexical|hybrid` conserva `semantic` como default.
Las estrategias mantienen sus nombres exactos de Sprints 1–2: `fixed_size` y
`structure_aware`. Los tres modos aceptan `--top-k` (default 5).

BM25 funciona directamente con el corpus local sin credenciales ni Chroma:

```powershell
python -m nubbix_assist.cli query "matrimonio" --mode lexical --strategy fixed_size --top-k 3
python -m nubbix_assist.cli query "#it-help MFA" --mode lexical --strategy structure_aware
python -m nubbix_assist.cli query "¿Cómo se presenta una factura en ExpenseHub?" --mode lexical
python -m nubbix_assist.cli query "¿Cuándo se realizan los backups de producción?" --mode lexical
python -m nubbix_assist.cli query "¿Cuál es el crédito anual de capacitación y cómo se solicita el reembolso en ExpenseHub?" --mode lexical
```

Demo híbrida reproducible sin API, en un índice fake separado:

```powershell
python -m nubbix_assist.cli --provider fake --dimensions 128 --index-dir data/indexes/sprint3-demo index --strategy both
python -m nubbix_assist.cli --provider fake --dimensions 128 --index-dir data/indexes/sprint3-demo query "¿Cuándo se realizan los backups de producción?" --mode hybrid --strategy structure_aware --top-k 5 --rrf-k 60 --candidate-k 20
python -m nubbix_assist.cli --provider fake --dimensions 128 --index-dir data/indexes/sprint3-demo query "ExpenseHub" --mode hybrid --strategy fixed_size --top-k 3
```

Para comparar, repetir la consulta cambiando `--mode semantic`, `--mode lexical`
y `--mode hybrid`, manteniendo estrategia y top-k. La demo anterior utiliza
embeddings fake; no mide calidad semántica de Gemini. Los tests usan directorios
temporales para no tocar los índices reales. Las rutas de demo quedan ignoradas.

Con un índice Google compatible **ya existente**, estos comandos consumen API
para el embedding de la consulta y requieren autorización para ejecutarlos:

```powershell
python -m nubbix_assist.cli query "ExpenseHub" --mode semantic --strategy structure_aware
python -m nubbix_assist.cli query "ExpenseHub" --mode hybrid --strategy structure_aware --rrf-k 60
```

La consulta no regenera embeddings documentales. Corpus/configuración distintos
fallan con las validaciones del manifiesto, antes del embedding de consulta.
Si el proveedor falla, hybrid falla explícitamente; no devuelve lexical como
si fuera hybrid. Un índice ausente no se crea desde `query`.

Cada resultado JSON conserva los campos del chunk original (`chunk_id`, `source`,
`heading_paths`, `text`, hashes y posiciones) y agrega:

| Campo | Significado |
| --- | --- |
| `rank`, `mode` | Posición final desde 1 y modo de retrieval |
| `semantic_rank`, `distance` | Posición semántica y distancia coseno original |
| `lexical_rank`, `bm25_score` | Posición lexical y score BM25 |
| `rrf_score` | Suma `1 / (rrf_k + rank)` de las listas presentes |

Los campos no aplicables valen `null`. Ningún score es una probabilidad.
`--rrf-k` es un entero >= 0 (default 60). `--candidate-k` controla candidatos por
buscador en hybrid: default `max(20, top_k)`, mínimo `top_k`. Estos dos parámetros
solo afectan hybrid. RRF deduplica por ID; empate por ID ascendente. Se conservan
posiciones y diagnósticos por buscador, sin mezclar estrategias.

BM25 se reconstruye en memoria por estrategia, sin nueva dependencia ni índice
lexical persistente. Usa encabezados y texto del chunk, `k1=1.5`, `b=.75`, IDF
positivo, Unicode NFC y casefold; conserva tildes, `ExpenseHub`, `MFA` y `#it-help`
como términos completos normalizados a minúsculas. No elimina stopwords ni agrega
sinónimos. “¿Qué hago si pierdo mi notebook?” es un fallo lexical conocido: el
corpus utiliza “pérdida” y “equipo corporativo”. La consulta “pérdida equipo
corporativo” recupera esa evidencia. No se declara que el fake resuelva el caso.

Para este corpus pequeño el adaptador semántico trae toda la colección y resuelve
empates por distancia e ID antes del corte; escalar requerirá revisar este costo.
Los tests de evidencia con candidatos amplios no equivalen a precision/recall.
No hay un método ganador hasta evaluar el golden dataset con configuración fija.
Ver [ADR-003](docs/ADR-003-hybrid-retrieval.md) e
[informe Sprint 3](docs/sprint3-report-2026-11-22.md), con ejemplos y límites.

## Corpus y resultados iniciales

Ubicar los tres Markdown originales de Henry, sin modificarlos, en `data/corpus/`:
`hr_policies.md`, `it_manual.md`, `finance_processes.md`. Obtenerlos del material
del PI Módulo 2 del aula de SoyHenry; no se incluye una URL de descarga porque
no se verificó una dirección pública. Los textos permanecen locales e ignorados
por Git. Si falta un documento o está vacío, la carga falla explícitamente.

Conteos obtenidos sobre los archivos locales provistos el 2026-11-21:

| Documento | Palabras fuente | Fixed 80/16 | Structure-aware |
| --- | ---: | ---: | ---: |
| HR | 443 | 7 | 6 |
| IT | 449 | 7 | 6 |
| Finance | 448 | 7 | 6 |
| **Total** | **1340** | **21** | **18** |

El mínimo de 20 chunks se cumple con fixed-size. Structure-aware conserva las
18 secciones naturales: no se fragmentan para alcanzar una cuota. Ventanas
finales de 59–65 palabras; secciones de 43–95 palabras. Las palabras se cuentan
por espacios en blanco, incluyendo Markdown; no equivalen a tokens del modelo.

La decisión es provisional: **no hay aún métricas de retrieval ni una estrategia
ganadora**. Ver [ADR-001](docs/ADR-001-chunking.md) para parámetros, trazabilidad,
limitaciones y próximos puntos de revisión.

## Validación

76 tests pasan con los tres documentos locales (Sprints 1–3 y bootstrap local, 2026-11-22): cobertura del texto, overlap,
IDs reproducibles, posiciones, encabezados, listas y condiciones completas,
errores de carga y mínimo de chunks. Los tests unitarios usan ejemplos sintéticos
mínimos exclusivamente para verificar algoritmos; no agregan corpus empresarial.
Los tests de integración del corpus se omiten explícitamente si no hay corpus local;
puede indicarse otra ubicación con `NUBBIX_CORPUS_DIR`. Una carga incompleta falla.
Sprint 2 agrega contratos SDK simulados y Chroma real en directorios temporales,
incluida reapertura entre procesos, con red bloqueada. Ningún test usa credenciales.
Ocho pruebas adicionales verifican carga de `.env`, precedencia, ausencia,
resolución independiente del directorio actual, instalaciones wheel, desactivación,
orden del bootstrap y ausencia de efectos al importar, usando solo claves ficticias.

Ambas estrategias usan versión 2 tras corregir el parser compartido: regenerar
IDs de chunks de v1. No cambian los hashes documentales ni los conteos del corpus.
Ver [informe de auditoría](docs/audit-sprint1-2026-11-22.md) y el ADR para hallazgos,
contratos, límites de tokenización y decisiones antes de Sprint 2.

## Organización y relación con M1

`src/nubbix_assist/` contiene modelos, carga, segmentación, embeddings, indexación y CLI;
`tests/` contiene pruebas; `docs/` contiene decisiones. `data/corpus/` conserva
fuentes locales; `data/processed/` queda reservado para derivados locales.

Repositorio independiente de [nubbix-ai-triage](https://github.com/Cold30/nubbix-ai-triage),
con historial propio, sin fork ni submódulos. No se copió código de M1.

Asistencia de IA en Sprint 1: se pidió inspeccionar el checkout y los tres
documentos, implementar modelos y dos chunkers con trazabilidad y tests, sin
inventar corpus ni incorporar LLM/embeddings/vector DB. La inspección llevó a
conservar secciones completas y proponer 80/16 como baseline pendiente de evals.
En Sprint 2 se agregaron providers, manifiestos y persistencia con tests offline;
no se ejecutó la API real ni se implementaron componentes de Sprint 3.

En Sprint 3 se agregaron BM25, un adaptador semántico, RRF y tres modos CLI.
La validación fue offline, con fake y sockets bloqueados; no se realizaron llamadas
a Google, cambios al corpus, commits ni push. El contrato conserva la evidencia
necesaria para generación con citas en Sprint 4, implementado a continuación.

## Generación RAG — Sprint 4

Arquitectura: retrieval existente -> ContextBuilder -> generador -> Pydantic ->
CitationValidator -> contrato JSON Henry. `query` sigue devolviendo fragmentos;
`ask` genera una respuesta. El servicio usa Protocols y no depende de Chroma ni Google.

```powershell
# Llamada real: envía pregunta/evidencia a Google y consume cuota.
python -m nubbix_assist.cli ask "¿Cuántos días corresponden por matrimonio?" --strategy structure_aware --mode hybrid --top-k 5
# Offline: BM25 real local, generador fake que por defecto se abstiene.
python -m nubbix_assist.cli ask "¿Cuántos días corresponden por matrimonio?" --mode lexical --generator fake
```

`--provider` controla únicamente embeddings; `--generator` controla generación.
Para usar un índice de embeddings fake elegir `--provider fake` antes del comando.
No mezclar índices Google y fake. `ask` nunca indexa ni reembebe documentos;
semantic/hybrid requieren índice existente y embeben la pregunta.

Generador por defecto `gemini-3.8-flash`, estable según documentación oficial
consultada, con structured output nativo. Configurar en `.env` o entorno:

| Variable | Default |
| --- | --- |
| `NUBBIX_GENERATION_MODEL` | `gemini-3.8-flash` |
| `NUBBIX_GENERATION_TEMPERATURE` | `1.0` |
| `NUBBIX_GENERATION_MAX_TOKENS` | `4096` |
| `NUBBIX_GENERATION_TIMEOUT_MS` | `60000` |

`--model` prevalece sobre entorno. `GEMINI_API_KEY` se reutiliza; no usar el modelo
de embeddings para generar. Un intento por request, sin retries de aplicación.

Ejemplo exacto con el fake por defecto:

```json
{
  "user_question": "¿Cuántos días corresponden por matrimonio?",
  "system_answer": "No encontré información suficiente en la documentación disponible para responder esa consulta.",
  "chunks_related": []
}
```

Es un ejemplo de contrato, no una conclusión sobre suficiencia del corpus: el fake
siempre se abstiene salvo salida guionada en tests. El informe incluye un ejemplo
positivo guionado con evidencia sintética HR + Finance.

`--max-context-chunks` (5) y `--max-context-chars` (24000) limitan chunks completos
y tamaño Unicode del contexto JSON. Omisiones generan advertencia por stderr y
diagnóstico interno; si no cabe el primero, falla. No se corta texto silenciosamente.
El prompt `rag-v1` separa instrucciones de documentación no confiable y exige
responder solo con evidencia. Las citas se reconstruyen desde retrieval, nunca
desde fuentes/textos libres del LLM. IDs inventados o duplicados son errores.

Stdout contiene solo JSON público en éxito, con exactamente `user_question`,
`system_answer`, `chunks_related`; errores: status 1 y diagnóstico por stderr.
Una abstención explícita es distinta de un error de Google, red, cuota o auth.
Sin hits se abstiene sin generar; tener hits no garantiza suficiencia.

La suite usa unittest, fakes, SDK mockeado y Chroma temporal, sin Google real:

```powershell
python -m unittest discover -s tests -v
python -m pip check
```

Smoke opcional, **solo al ejecutarlo con autorización explícita de cuota/costo**:

```powershell
# Requiere índice Google existente compatible; nunca lo regenera.
python -m nubbix_assist.cli smoke-rag-google --allow-api --strategy structure_aware --mode hybrid --top-k 5
# Agrega pregunta de capacitación con evidencia HR y Finance:
python -m nubbix_assist.cli smoke-rag-google --allow-api --include-cross-domain --top-k 5
```

No fue ejecutado en este sprint. Verifica matrimonio y opcionalmente capacitación,
JSON y citas; no reemplaza evaluación offline. Una cita válida no prueba respaldo
semántico. Persisten riesgos de alucinaciones, inyección y omisión de condiciones;
los tests de inyección con fake solo validan límites estructurales. No hay golden
dataset, métricas de groundedness, juez en línea ni UI. Detalles y alternativas en
[ADR-004](docs/ADR-004-rag-generation.md).
