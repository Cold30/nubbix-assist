# Nubbix Assist

Asistente de consulta sobre documentación interna de HR, IT y Finance, desarrollado
como Proyecto Integrador M2 de AI Engineering de SoyHenry. Implementa un flujo
RAG con indexación reproducible, búsqueda semántica, léxica e híbrida, y generación
de respuestas con referencias verificadas contra los fragmentos recuperados.

**Sprint 5A completado:** golden dataset de 30 preguntas y benchmark real de las
seis combinaciones de segmentación y búsqueda. La evaluación de recuperación
abarca 27 preguntas respondibles; las otras tres están fuera del corpus y quedan
reservadas para evaluar abstenciones. Sprint 5B se cerró con
107/108 juicios válidos y una limitación explícita (`complete=false`).

La configuración candidata es **structure-aware + hybrid con k=3**.
Structure-aware + semantic alcanza la misma cobertura completa en k=3; la ventaja
híbrida en primera posición es de una pregunta neta. Los resultados se detallan
en el [benchmark](#resultados-de-sprint-5a) y no cambian los defaults de la CLI.

## Contenido

- [Arquitectura](#arquitectura)
- [Corpus y segmentación](#corpus-y-segmentación)
- [Preparación local](#preparación-local)
- [Indexación y consulta](#indexación-y-consulta)
- [Modos de búsqueda](#modos-de-búsqueda)
- [Generación de respuestas](#generación-de-respuestas)
- [Resultados de Sprint 5A](#resultados-de-sprint-5a)
- [Cómo se interpretan las métricas](#cómo-se-interpretan-las-métricas)
- [Reproducir la evaluación](#reproducir-la-evaluación)
- [Validación y documentación](#validación-y-documentación)

## Arquitectura

La indexación se ejecuta por separado de las consultas. Cada fragmento conserva
su fuente, encabezados, posiciones en el documento y hashes para poder rastrear
la evidencia hasta el texto original.

```text
Indexación
Markdown → carga y validación → fixed_size / structure_aware
         → embeddings → colecciones Chroma separadas + manifiestos

Consulta
Pregunta → semantic (Chroma) / lexical (BM25) / hybrid (fusión RRF)
         → fragmentos ordenados y evidencia trazable              [query]
         → ContextBuilder → generador → Pydantic → CitationValidator
         → JSON con respuesta y referencias                     [ask]

Evaluación de retrieval
Golden con evidencia fuente → rankings → métricas → JSON + Markdown
```

Los manifiestos impiden consultar índices incompatibles con el corpus o la
configuración. `query` devuelve fragmentos; `ask` genera una respuesta sin
indexar ni regenerar embeddings documentales. El servicio RAG usa interfaces
`Protocol` para separar la lógica de los adaptadores de Google y Chroma.
La validación de citas comprueba referencias y estructura; el respaldo semántico
de la respuesta requiere una evaluación de groundedness independiente.

## Corpus y segmentación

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

Fixed-size utiliza ventanas de 80 palabras con overlap de 16; structure-aware
mantiene las secciones naturales del Markdown. Ambas estrategias usan versión 2.
Los resultados de Sprint 5A comparan estas dos segmentaciones con la misma
evidencia fuente. Ver [ADR-001](docs/ADR-001-chunking.md) para parámetros,
trazabilidad y decisiones de segmentación.

## Preparación local

Python 3.11 o superior. Desde la raíz del repositorio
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

Estos comandos no llaman a Google. Antes de inspeccionar los chunks, ubicar los
tres documentos indicados en [Corpus y segmentación](#corpus-y-segmentación).

## Indexación y consulta

Para desarrollo local, copiar la plantilla y completar `GEMINI_API_KEY` en `.env`
con un editor local, sin compartir ni versionar su valor. Si ya existe `.env`,
conservarlo en lugar de volver a copiar la plantilla:

```powershell
Copy-Item .env.example .env
```

La CLI carga `.env` desde la raíz del checkout que contiene `src/` y
`pyproject.toml`, sin buscarlo en el directorio actual ni en carpetas superiores.
Las variables del entorno tienen prioridad (`override=False`), incluso vacías.
La ausencia del archivo no impide ejecutar comandos locales. Una instalación
wheel requiere variables de entorno; no carga `.env` automáticamente.
`PYTHON_DOTENV_DISABLED=1` desactiva la carga. El bootstrap no tiene efectos al
importar el paquete. `.env` está ignorado por Git y no se imprimen secretos.

**Cuota y privacidad:** la indexación Google envía texto del corpus; las
consultas semánticas e híbridas envían la pregunta. Estas operaciones consumen
cuota y deben ejecutarse únicamente con autorización. `inspect` es local.

Los índices del benchmark usan `remote-count-v1`. Los ejemplos Google siguientes
explicitan esa política para mantener compatibilidad. Para indexar, elegir una
estrategia o `both`; no es necesario ejecutar las tres variantes:

```powershell
python -m nubbix_assist.cli --token-policy remote-count-v1 index --strategy fixed_size
python -m nubbix_assist.cli --token-policy remote-count-v1 index --strategy structure_aware
python -m nubbix_assist.cli --token-policy remote-count-v1 index --strategy both
python -m nubbix_assist.cli inspect
python -m nubbix_assist.cli --token-policy remote-count-v1 query "¿Cuántos días corresponden por matrimonio?" --strategy structure_aware --top-k 3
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

Smoke de embeddings opcional, **no ejecutado según el informe de Sprint 2**:
requiere autorización explícita y usa un índice temporal, 18 embeddings de documentos y 1 de consulta, sin reintentos
automáticos. Comprueba evidencia HR original en top 3:

```powershell
python -m nubbix_assist.cli smoke-google --allow-api
```

Límites: `gemini-embedding-001` admite 2.048 tokens. El presupuesto local inicial
de 1.024 bytes UTF-8 del texto enriquecido es una precaución, **no un conteo exacto
ni garantía certificada de tokens**. `--token-policy remote-count-v1` pide conteo
oficial para el mismo modelo y falla si no está soportado, sin fallback a otro
tokenizer. No se usa `auto_truncate`, que el SDK reserva para Vertex. El benchmark
real utilizó `remote-count-v1`; esa ejecución no certifica por sí sola una garantía
general de no truncamiento del servicio. Se mantienen ventanas por palabras para
no invalidar el baseline.
Ver [ADR-002](docs/ADR-002-embeddings-vector-store.md) y
[informe Sprint 2](docs/sprint2-report-2026-11-22.md).

En `python -m nubbix_assist.inspect_chunks`, `--corpus-dir` permite otra ubicación
y `--show-chunks` incluye texto y metadatos
en JSON para revisión local; sin esa opción solo se imprimen conteos y hashes.
Para guardar resultados, usar `data/processed/` (ignorado por Git) y UTF-8.

## Modos de búsqueda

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
python -m nubbix_assist.cli --token-policy remote-count-v1 query "ExpenseHub" --mode semantic --strategy structure_aware
python -m nubbix_assist.cli --token-policy remote-count-v1 query "ExpenseHub" --mode hybrid --strategy structure_aware --rrf-k 60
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
La comparación cuantitativa sobre golden v1 se presenta en los resultados de
Sprint 5A; no establece un ganador general fuera de ese dataset.
Ver [ADR-003](docs/ADR-003-hybrid-retrieval.md) e
[informe Sprint 3](docs/sprint3-report-2026-11-22.md), con ejemplos y límites.

## Generación de respuestas

`ask` añade generación al retrieval y devuelve el contrato JSON del proyecto:
`user_question`, `system_answer` y `chunks_related`.

```powershell
# Llamada real: envía pregunta/evidencia a Google y consume cuota.
python -m nubbix_assist.cli --token-policy remote-count-v1 ask "¿Cuántos días corresponden por matrimonio?" --strategy structure_aware --mode hybrid --top-k 5
# Offline: BM25 real local, generador fake que por defecto se abstiene.
python -m nubbix_assist.cli ask "¿Cuántos días corresponden por matrimonio?" --mode lexical --generator fake
```

`--provider` controla únicamente embeddings; `--generator` controla generación.
Para usar un índice de embeddings fake elegir `--provider fake` antes del comando.
No mezclar índices Google y fake. `ask` nunca indexa ni reembebe documentos;
semantic/hybrid requieren índice existente y embeben la pregunta.

El adaptador Google solicita salida estructurada. El modelo configurado por
defecto en el código es `gemini-3.8-flash`; su disponibilidad depende del proveedor
y de la cuenta. Configurar en `.env` o entorno:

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
siempre se abstiene salvo salida guionada en tests. El [informe de Sprint 4](docs/sprint4-report-2026-11-23.md) incluye un ejemplo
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
python -m nubbix_assist.cli --token-policy remote-count-v1 smoke-rag-google --allow-api --strategy structure_aware --mode hybrid --top-k 5
# Agrega pregunta de capacitación con evidencia HR y Finance:
python -m nubbix_assist.cli --token-policy remote-count-v1 smoke-rag-google --allow-api --include-cross-domain --top-k 5
```

Estos smokes no se ejecutaron en Sprint 4, según su informe. Verifican matrimonio
y opcionalmente capacitación, JSON y citas; no reemplazan una evaluación de calidad. Una cita válida no prueba respaldo
semántico. Persisten riesgos de alucinaciones, inyección y omisión de condiciones;
los tests de inyección con fake solo validan límites estructurales. Sprint 5A
agrega el golden dataset y métricas de retrieval; Sprint 5B documenta
groundedness con juez independiente de la CLI productiva. No hay UI. Detalles y alternativas de Sprint 4 en
[ADR-004](docs/ADR-004-rag-generation.md).

## Resultados de Sprint 5A

Corrida real del **23 de noviembre de 2026**, con embeddings Google para las
consultas semánticas e híbridas y BM25 local para la búsqueda léxica. Se evaluaron
dos estrategias de segmentación por tres modos de búsqueda; no se generaron
respuestas durante el benchmark.

Golden v1 contiene **30 preguntas**: 24 de dominio, 3 multifuente y 3 fuera del
corpus. Las **27 respondibles** tienen 35 unidades obligatorias de evidencia,
anotadas sobre los documentos originales con citas literales, posiciones y
hashes. Las etiquetas son independientes de la segmentación y de los rankings.
Ver [dataset y esquema](data/golden/README.md).

La tabla muestra medias macro: cada pregunta respondible pesa igual.
Precision y Recall se expresan como proporciones entre 0 y 1; cobertura completa
indica cuántas de las 27 preguntas recuperan toda su evidencia obligatoria.
Las tres preguntas `abstain` tienen métricas `null` y **no intervienen en estas
medias**. Sus rankings se conservan; las abstenciones del producto se evaluaron
por separado en Sprint 5B.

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
La evaluación de generación y abstenciones se documenta por separado en
[Sprint 5B](docs/sprint5b-report-2026-11-26.md).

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

El [informe de Sprint 5A](docs/sprint5a-report-2026-11-23.md) conserva el análisis,
la procedencia, los hashes y la auditoría del reporte original. Los artefactos
locales `report.json` y `summary.md` permanecen ignorados por Git en
`data/evaluation-reports/20261123T050616Z-8cdf5d46/`.

## Cómo se interpretan las métricas

En golden v1, una **unidad de evidencia** es un pasaje del documento original
que contiene una regla o información necesaria para responder. Una pregunta
puede requerir varias unidades, incluso de documentos diferentes; todas son
obligatorias. `k` representa las primeras posiciones del ranking evaluado.

| Métrica | Qué mide y cómo se calcula |
| --- | --- |
| **Precision@k** | Proporción de las primeras `k` posiciones ocupadas por fragmentos que contienen, cada uno, al menos una unidad de evidencia completa. El numerador acredita una sola vez cada ID de chunk; el denominador siempre es `k`, aunque se devuelvan menos resultados. |
| **Recall@k** | Fracción de las unidades obligatorias cuya evidencia se recupera por completo. Para cada unidad se unen los intervalos de texto (spans) recuperados de su misma fuente; varios fragmentos pueden reconstruir una unidad que ninguno contiene íntegra por separado. |
| **Hit Rate@k** | Proporción de preguntas con al menos una unidad de evidencia completamente cubierta. Usa el mismo criterio de unión de spans que Recall; un acierto no implica reunir todo lo necesario para responder. |
| **Cobertura completa@k** (`All Evidence`) | Proporción de preguntas con todas sus unidades obligatorias cubiertas. En la tabla se presenta como cantidad de preguntas sobre 27. |

Por ejemplo, si una pregunta requiere dos unidades y los primeros tres fragmentos
contienen completa solo una de ellas, tiene Recall@3 de 0.5, un hit y cobertura
completa igual a 0. Si solo uno de esos fragmentos recibe crédito individual,
su Precision@3 es 1/3.

La unión de spans permite únicamente huecos de espacios en blanco descartados
por el segmentador; no puede faltar texto de la evidencia. Por eso es posible
tener Precision@k igual a 0 y Recall@k positivo: varios fragmentos parciales
pueden reconstruir una unidad completa sin que ninguno la contenga por sí solo.
El solapamiento no multiplica el recall; un ID repetido ocupa una posición y
no recibe crédito adicional en precisión.

El reporte también incluye **Novel Precision@k**, que acredita un fragmento solo
si aporta alguna unidad completa todavía no acreditada por fragmentos anteriores.
Permite contrastar la precisión habitual, donde IDs diferentes con evidencia
equivalente pueden recibir crédito. Ambas precisiones coinciden en esta corrida;
eso no demuestra ausencia de solapamiento o contexto redundante.

### Límites de interpretación

- El dataset es pequeño, pertenece a un único corpus y fue redactado por un solo
  etiquetador; aún no tiene segunda revisión humana independiente ni análisis de
  significancia estadística. La candidatura describe golden v1.
- La precisión depende de la granularidad: un fragmento extenso recibe crédito
  aunque incluya texto ajeno a la pregunta. Igual `k` no equivale a igual
  presupuesto de tokens entre estrategias. Un P@5 cercano a 0.22 puede coexistir
  con recall perfecto; no mide densidad de texto útil.
- Recuperar evidencia y validar citas no demuestra que una respuesta la utilice
  correctamente. Groundedness, generación y abstenciones se documentan
  por separado en el informe de Sprint 5B, con sus denominadores y limitaciones.
- Los embeddings fake verifican el funcionamiento y la reproducibilidad del
  runner; no sirven para medir la calidad semántica de Google.

Las definiciones, reglas de crédito y alternativas metodológicas están en
[ADR-005](docs/ADR-005-retrieval-evaluation.md).

## Reproducir la evaluación

Desde la raíz del repositorio, con el entorno del proyecto activo:

```powershell
# Suite offline completa; ninguna API de Google
python -m unittest discover -s tests -v

# BM25 real sobre el corpus local; ambas estrategias, sin API ni Chroma
python -m nubbix_assist.evaluation --modes lexical --ks 1 3 5 --candidate-k 20

# Las seis combinaciones con embeddings fake en memoria: prueba del runner
python -m nubbix_assist.evaluation --backend fake --modes semantic lexical hybrid --ks 1 3 5 --candidate-k 20
```

Cada ejecución genera `data/evaluation-reports/<fecha-UTC>-<id>/report.json`
y `summary.md`, ignorados por Git. `--output <directorio-nuevo>` permite fijar
el destino; un directorio existente se rechaza antes de cualquier API.
La exportación usa creación exclusiva y conserva todas las corridas anteriores.
No elegir un destino fuera de las exclusiones Git sin revisar sus contenidos.

Evaluación real completada el 2026-11-23. Comando equivalente para reproducirla
(requiere autorización para una nueva ejecución):

```powershell
# SOLO ejecutar con autorización: consume cuota Google para embeddings de preguntas
python -m nubbix_assist.evaluation --backend google --modes semantic lexical hybrid --ks 1 3 5 --candidate-k 20 --rrf-k 60 --dimensions 768 --token-policy remote-count-v1 --index-dir data/indexes/chroma --allow-api
```

Los dos índices locales verificados utilizan `gemini-embedding-001`, 768
dimensiones y `remote-count-v1`. Esta política debe coincidir con sus manifiestos.
El runner comprueba ambos índices antes de la primera consulta, no ejecuta
`index`, no reconstruye colecciones y no genera embeddings de documentos.
Cache compartida: hasta 30 queries únicas, con un `embed_content` y un
`count_tokens` por pregunta bajo esa política (hasta 60 llamadas de proveedor
si todas completan). La ejecución se detiene ante errores; no hay fallback.
Lexical no necesita `--allow-api`, credenciales ni embeddings.

El JSON incluye dataset, hashes de corpus/código, configuración, runtime,
manifiestos, mapeo de evidencia, rankings y métricas por pregunta/agregadas.
Fecha y directorio varían por corrida; con mismos inputs/configuración los
resultados fake/lexical son deterministas. Google/Chroma pueden depender de
versiones y ejecución: fijar dependencias y conservar reportes.
Groundedness LLM-as-judge y evaluación de abstenciones quedan para Sprint 5B.

## Evaluación de generación — Sprint 5B

Cierre con limitación: 60 generaciones, 60 recuperaciones y **107/108 juicios
válidos**; `complete=false` por un grounding inválido de Semantic/HR03. No se
realizarán más llamadas para este experimento. Valores micro, con denominador real:

| Configuración | Groundedness | Answer Coverage | Soporte de pares de citas | Abstención correcta | Juicios válidos |
|---|---:|---:|---:|---:|---:|
| Structure-aware + Hybrid | 39/39 | 50/50 | 40/45 (88,89%) | 3/3 | 54/54 |
| Structure-aware + Semantic | 38/38 | 51/51 | 39/44 (88,64%) | 3/3 | 53/54 |

Los denominadores difieren y no justifican superioridad. Ver [informe final](docs/sprint5b-report-2026-11-26.md),
[ADR-006](docs/ADR-006-generation-evaluation.md) y [evidencia revisada](docs/benchmarks/README.md)
para macro, poblaciones evaluadas, recuperación selectiva, calibración y límites.

## Validación y documentación

Validación de cierre: **235 tests del repositorio aprobados**, más 14 tests
del controlador externo; `pip check` y `git diff --check` correctos. Los comandos para verificar el checkout local son:

```powershell
python -m unittest discover -s tests -v
python -m pip check
```

La suite usa `unittest`, fixtures sintéticos, SDK simulado y Chroma real en
directorios temporales, con red bloqueada y sin credenciales. Cubre trazabilidad,
segmentación, manifiestos, persistencia, retrieval, contrato RAG, carga de `.env`
y evaluación. Los ejemplos sintéticos no amplían el corpus empresarial.
Los tests de integración del corpus se omiten explícitamente si no hay documentos
locales; `NUBBIX_CORPUS_DIR` permite indicar otra ubicación. Una carga incompleta
falla explícitamente.

### Estructura del repositorio

| Ruta | Contenido |
| --- | --- |
| `src/nubbix_assist/` | Modelos, corpus, segmentación, embeddings, retrieval, generación, evaluación y CLI |
| `tests/` | Pruebas offline y contratos de integración |
| `docs/` | Decisiones de arquitectura e informes por sprint |
| `data/corpus/` | Documentos originales locales, ignorados por Git salvo su guía |
| `data/golden/` | Preguntas, respuestas de referencia y evidencia fuente de golden v1 |
| `data/indexes/` | Índices locales y rutas separadas para demos, ignorados por Git |
| `data/processed/`, `data/evaluation-reports/` | Derivados y reportes locales ignorados por Git |

### Decisiones e informes

| Tema | Decisión | Evidencia de implementación |
| --- | --- | --- |
| Segmentación y trazabilidad | [ADR-001](docs/ADR-001-chunking.md) | [Auditoría de Sprint 1](docs/audit-sprint1-2026-11-22.md) |
| Embeddings e índices persistentes | [ADR-002](docs/ADR-002-embeddings-vector-store.md) | [Sprint 2](docs/sprint2-report-2026-11-22.md) |
| BM25, búsqueda semántica y RRF | [ADR-003](docs/ADR-003-hybrid-retrieval.md) | [Sprint 3](docs/sprint3-report-2026-11-22.md) |
| Generación y validación de citas | [ADR-004](docs/ADR-004-rag-generation.md) | [Sprint 4](docs/sprint4-report-2026-11-23.md) |
| Golden y métricas de recuperación | [ADR-005](docs/ADR-005-retrieval-evaluation.md) | [Sprint 5A](docs/sprint5a-report-2026-11-23.md) |
| Groundedness, coverage, citas y abstenciones | [ADR-006](docs/ADR-006-generation-evaluation.md) | [Sprint 5B](docs/sprint5b-report-2026-11-26.md) |

Repositorio independiente de [nubbix-ai-triage](https://github.com/Cold30/nubbix-ai-triage),
con historial propio, sin fork ni submódulos. No se copió código de M1.
El desarrollo asistido por IA y sus validaciones se documentan en los informes
por sprint; los reportes distinguen pruebas offline de ejecuciones con Google.
