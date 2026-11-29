# Nubbix Assist

![Python 3.11+](https://img.shields.io/badge/Python-3.11%2B-3776AB)
![Tests offline: 253](https://img.shields.io/badge/tests_offline-253_aprobados-2E7D32)
![Juicios válidos: 156/162](https://img.shields.io/badge/juicios_v%C3%A1lidos-156%2F162-8A6500)

Asistente documental RAG para resolver consultas de **HR, IT y Finance** sin revisar
cada manual por separado. Recupera evidencia de tres documentos Markdown y genera
respuestas JSON trazables a su contenido, a partir de preguntas en lenguaje natural.
Proyecto académico de AI Engineering de Henry, con implementación modular en Python.

## Características

- Ingesta reproducible y dos estrategias de chunking seleccionables por parámetro.
- Chroma persistente con colecciones separadas y manifiestos de compatibilidad.
- Retrieval semántico, BM25 léxico e híbrido mediante Reciprocal Rank Fusion (RRF).
- Contexto acotado, citas reconstruidas desde fuentes y abstención por insuficiencia.
- Contratos Pydantic estrictos; prompts externalizados y versionados.
- Evaluación separada de retrieval y generación con golden y LLM-as-judge.

## Arquitectura y tecnologías

```mermaid
flowchart LR
    D[3 documentos Markdown] --> L[Carga y validación]
    L --> C{Chunking}
    C --> F[Fixed-size]
    C --> S[Structure-aware]
    F --> E[Embeddings]
    S --> E
    E --> V[(Chroma persistente)]
    C --> B[BM25 por estrategia]
    Q[Pregunta] --> QE[Embedding de consulta]
    QE --> H[Retriever híbrido: RRF]
    Q --> H
    V --> H
    B --> H
    H --> X[ContextBuilder]
    X --> G[Generador + prompt]
    G --> J[Pydantic + validador de citas]
    J --> O[JSON con fuentes o abstención]
```

Python, Pydantic, Chroma, Google GenAI SDK y python-dotenv. Servicios con `Protocol`
e interfaces independientes para retrieval, generación, contexto y persistencia. RRF suma `1 / (60 + rank)` por buscador, deduplica por ID
y desempata por ID. Hybrid usa 20 candidatos por rama y entrega los primeros 3.

## Instalación

Requiere Python 3.11+; reproducibilidad verificada con Python 3.13.2 en Windows.
Desde PowerShell:

```powershell
git clone https://github.com/Cold30/nubbix-assist.git
Set-Location nubbix-assist
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -e .
python -m nubbix_assist.inspect_chunks
```

El corpus original está incluido en `data/corpus/`, con publicación autorizada por
Henry según lo informado por el desarrollador. Sus hashes se verifican contra el
golden. No se necesitan descargas del aula, credenciales ni índices preexistentes
para las pruebas y demos offline. Dependencias fijadas en [pyproject.toml](pyproject.toml).

## Configuración

La demo offline no necesita `.env`. Para un uso futuro de Google autorizado, copiar
[.env.example](.env.example) a `.env` solo si ese archivo todavía no existe y editarlo localmente.

| Variable | Función / default del código |
|---|---|
| `GEMINI_API_KEY` | Credencial Google; requerida únicamente para llamadas reales |
| `NUBBIX_GENERATION_MODEL` | Modelo generativo; `gemini-3.8-flash` |
| `NUBBIX_GENERATION_TEMPERATURE` | Temperatura; `1.0` |
| `NUBBIX_GENERATION_MAX_TOKENS` | Máximo de salida; `4096` |
| `NUBBIX_GENERATION_TIMEOUT_MS` | Timeout; `60000` ms |

El benchmark utilizó **`gemini-3.5-flash-lite`** como generador y juez; no se cambió
el default productivo. La disponibilidad futura de modelos depende del proveedor.
El entorno prevalece sobre `.env`, ignorado por Git; `--model` prevalece sobre su variable. Los embeddings reales usan `gemini-embedding-001`, 768
dimensiones y normalización L2. Su política debe coincidir con el manifiesto del índice.

## Indexación y consulta

Demo funcional sin APIs: embeddings fake deterministas y generador fake.
Las opciones globales van antes del subcomando; los índices de demo quedan separados.

```powershell
python -m nubbix_assist.cli --provider fake --dimensions 128 --index-dir data/indexes/demo index --strategy both
python -m nubbix_assist.cli --provider fake --dimensions 128 --index-dir data/indexes/demo query "salario recibo" --strategy structure_aware --mode hybrid --top-k 3 --candidate-k 20 --rrf-k 60
python -m nubbix_assist.cli --provider fake --dimensions 128 --index-dir data/indexes/demo ask "salario recibo" --strategy structure_aware --mode hybrid --top-k 3 --generator fake
```

El fake de generación se abstiene por defecto: prueba el contrato, no calidad de IA.
`query` devuelve evidencia; `ask` genera el JSON público. Ninguno reconstruye índices.

Ejemplo positivo **real guardado**, Structure-aware + Hybrid @3, pregunta FI06.
El JSON conserva la respuesta y la cita completas; no es la salida del fake anterior.
Procedencia: [evidencia del ejemplo](docs/readme-example.json).

```json
{
  "user_question": "¿Cuándo depositan el salario y cuándo puedo descargar el recibo?",
  "system_answer": "El pago de haberes se efectúa el último día hábil de cada mes calendario mediante transferencia bancaria. Los recibos de sueldo digitales están disponibles para su descarga en el portal de People el primer día hábil del mes posterior.",
  "chunks_related": [
    {
      "chunk_id": "chk_f0fef81cc9793117a7352108556fb74cc3c9e4b9136190c6c38352de358a9592",
      "source": "data/corpus/finance_processes.md",
      "text": "## Fechas y Proceso de Cobro de Haberes\nEl pago de haberes (sueldos) se efectúa el último día hábil de cada mes calendario mediante transferencia bancaria a la cuenta declarada por el empleado.\nLos recibos de sueldo digitales están disponibles para descarga en el portal de People el primer día hábil del mes posterior.\n\n"
    }
  ]
}
```

## Evaluación

El [golden](data/golden/retrieval-v1.json) contiene **30 preguntas**: 27 respondibles
y tres negativas, con paráfrasis, sinónimos y casos multidocumento. Sus 35 unidades
de evidencia usan citas literales, hashes y offsets Unicode sobre texto LF.
Los [IDs esperados por estrategia](docs/academic/sprint62/expected-chunks-v1.json)
distinguen contenciones completas y fragmentos que necesitan combinarse.

```powershell
# Retrieval léxico local, ambas estrategias.
python -m nubbix_assist.evaluation --modes lexical --ks 1 3 5
# Seis combinaciones con embeddings fake: solo validación funcional.
python -m nubbix_assist.evaluation --backend fake --modes semantic lexical hybrid --ks 1 3 5
# Evaluador de generación offline; repetir con --strategy structure_aware.
python -m nubbix_assist.generation_evaluation --backend fake --strategy fixed_size --modes hybrid
```

Cada corrida crea un directorio nuevo en `data/evaluation-reports/`, ignorado por Git.
No sustituir resultados reales por resultados fake ni sobrescribir corridas anteriores.
Las ejecuciones reales están cerradas: **no realizar más reintentos**. El
[procedimiento para una evaluación futura](docs/evaluation-real.md) requiere autorización
explícita, presupuesto y control de cuota; no está autorizado por estos ejemplos.

## Chunking y resultados

Fixed-size usa ventanas de 80 palabras con overlap de 16: **21 chunks**.
Structure-aware conserva secciones Markdown: **18 chunks**. El mínimo académico
de 20 chunks se cumple en la primera estrategia; no se fragmentan secciones para inflar conteos.

Resultados definitivos de **Hybrid @3** sobre el mismo golden:

| Métrica | Fixed-size | Structure-aware |
|---|---:|---:|
| Precision@1, 27 preguntas | 88,89% | 96,30% |
| Recall@3 por evidencia, macro | 96,30% | 100% |
| Recall clásico por IDs@3, macro | 91,67% | 100% |
| Groundedness, micro | 32/32 claims · 23 preguntas | 39/39 claims · 27 preguntas |
| Answer Coverage, micro | 51/52 unidades · 26 preguntas | 50/50 unidades · 27 preguntas |
| Citation Pair Support, micro | 38/50 pares | 40/45 pares |
| Abstenciones correctas | 2/3 | 3/3 |
| Juicios válidos/aplicables | 49/54 | 54/54 |

Se conservaron **90 generaciones reales y 156/162 juicios válidos** entre las tres
configuraciones evaluadas, incluida Structure-aware + Semantic. El acumulado y
Fixed-size mantienen `complete=false`; hay seis juicios inválidos, sin imputación.

Retrieval excluye las tres negativas. Groundedness y citas excluyen abstenciones y
juicios inválidos; coverage excluye negativas y su juicio inválido. Micro suma unidades;
macro promedia preguntas. Recall por evidencia reconstruye unidades con spans;
recall clásico cuenta IDs con intersección positiva, incluso fragmentos parciales.
No son equivalentes ni deben combinarse indistintamente con la misma precisión.

**Decisión: Structure-aware + Hybrid @3.** Mejora recuperación, citas y abstenciones
con contexto bruto similar. En las 22 preguntas con ambos juicios válidos en ambas,
el soporte de pares es 37/49 frente a 33/36; groundedness y coverage son 100% en ese
subconjunto. Esto no demuestra superioridad general ni significancia estadística.
Ver [comparación y denominadores completos](docs/academic/sprint64/closure.md).

## Tests y reproducibilidad

```powershell
python -B -m unittest discover -s tests -v
python -B -m pip check
```

**253 tests aprobados**, cero omisiones, con red bloqueada en la auditoría. Se verificó
instalación en un entorno nuevo, CLI, cinco prompts desde wheel y flujos fake sin `.env`,
índices previos ni rutas del equipo del desarrollador como dependencias del runtime.
La [evidencia de reproducibilidad](docs/academic/sprint64/reproducibility.json) distingue
pruebas funcionales de calidad del proveedor. El replay histórico completo sí requiere
los checkpoints locales originales; se entregan proyecciones y raws representativos.

## Estructura y documentación

| Ruta | Contenido |
|---|---|
| `src/nubbix_assist/` | Corpus, chunking, adaptadores, retrieval, RAG, CLI y evaluadores |
| `src/nubbix_assist/prompts/` | Prompts versionados de generación y jueces |
| `data/corpus/`, `data/golden/` | Tres originales y dataset de referencia |
| `tests/` | Suite offline y fixtures |
| `scripts/` | Preparación de etiquetas y operación del benchmark histórico |
| `docs/` | ADRs, revisión del golden, auditoría y evidencia experimental |

Diseño: [chunking](docs/ADR-001-chunking.md), [vectores](docs/ADR-002-embeddings-vector-store.md),
[retrieval híbrido](docs/ADR-003-hybrid-retrieval.md), [RAG](docs/ADR-004-rag-generation.md),
[evaluación de retrieval](docs/ADR-005-retrieval-evaluation.md) y
[evaluación de generación](docs/ADR-006-generation-evaluation.md).
Ver también la [auditoría técnica](docs/academic/sprint64/technical-audit.md) y la
[guía de las 30 preguntas para revisión humana](docs/golden-review.md).

## Limitaciones y desarrollo asistido por IA

Corpus pequeño, un único golden y tres negativos; generador y juez comparten modelo.
El desarrollador confirmó la revisión humana del golden; no se probó resistencia general
a prompt injection. JSON estricto y citas literales no garantizan entailment.
El proveedor no es determinista; las transitivas no están completamente fijadas.
Los checkpoints no garantizan exactly-once ante caídas. No se ofrece disponibilidad
de modelos ni costos de API garantizados. No hay interfaz web ni acciones sobre sistemas.

**ChatGPT** se utilizó para mentoría técnica, planificación, discusión arquitectónica
y análisis de resultados. **Codex** asistió en implementación, pruebas, documentación,
diagnóstico y auditorías. El desarrollador supervisó decisiones, autorizó y ejecutó
las llamadas reales, revisó resultados y gestionó manualmente el versionado.
La [revisión humana declarada](docs/golden-review.md) cubre las 30 preguntas y los tres negativos.
