# nubbix-assist

Proyecto Integrador M2 de AI Engineering de SoyHenry: asistente de documentación interna con RAG.

## Estado

Sprint 2 implementado: modelos `Document`/`Chunk`, dos chunkers, embeddings Google
intercambiables por contrato, Chroma persistente y búsqueda vectorial con citas
trazables. Sin retrieval híbrido ni generación. **56 tests offline aprobados**;
Google real pendiente de smoke autorizado. Ningún chunker se declara ganador.

## Uso local

Python 3.11 o superior (validado en Windows con 3.12.1). Desde la raíz del repo
en PowerShell; dependencias directas fijadas: `google-genai==3.6.1`, `chromadb==1.5.9`
y `python-dotenv==1.2.4`:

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

56 tests pasan con los tres documentos locales (Sprint 2 y bootstrap local, 2026-11-22): cobertura del texto, overlap,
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
