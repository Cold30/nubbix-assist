# ADR-002: embeddings Google y Chroma persistente

- Fecha: 2026-11-22.
- Estado: implementado y validado offline; acceso/calidad de Google pendientes.
- Alcance: Sprint 2, sin BM25, RRF, reranking, generador, golden dataset ni UI.

## Decisiones y compatibilidad comprobada

`google-genai==3.6.1` y `chromadb==1.5.9` instalados y probados con Python 3.12.1
en Windows. Se fijan versiones directas en `pyproject.toml`; las transitivas no
están bloqueadas, por lo que un ambiente futuro puede resolver otras versiones.
`pip check` pasa. Sin LangChain: dos adaptadores y un servicio bastan.

Se conserva **`gemini-embedding-001`**, sin migrar a Embedding 2. Google documenta
2.048 tokens de entrada y salida de 128–3072 dimensiones, recomendando 768, 1536
y 3072. Se eligen 768 por tamaño de almacenamiento; no se midió su calidad frente
a 3072. `RETRIEVAL_DOCUMENT` y `RETRIEVAL_QUERY` se usan explícitamente, sin
mezclar configuraciones de Embedding 2. La tabla de deprecaciones consultada
mantiene 001 con fecha más temprana de cierre 2028-05-14; la disponibilidad de la
cuenta concreta no fue verificada. Estas fechas pueden cambiar.

Fuentes oficiales consultadas:
[embeddings](https://ai.google.dev/gemini-api/docs/embeddings),
[SDK Python](https://googleapis.github.io/python-genai/),
[TaskType](https://ai.google.dev/api/embeddings#TaskType),
[deprecaciones](https://ai.google.dev/gemini-api/docs/deprecations).

## Contrato y representación

`EmbeddingProvider` es un `Protocol` con configuración inmutable,
`embed_documents(texts)` y `embed_query(text)`. Google implementa llamadas reales;
el fake usa features léxicas hasheadas para pruebas reproducibles, sin afirmar
equivalencia semántica. El servicio depende del contrato, no de `google.genai`.

Se reutiliza `Chunk.text` como evidencia, substring exacto de `Document.text`
normalizado a LF, junto con source/hash/IDs/rutas/spans. No es una copia de bytes
CRLF ni reconstruye blancos omitidos fuera de ventanas fixed; los originales
permanecen locales intactos. No se añaden aliases ni campos de texto duplicados.

Representación `source-domain-context-v1`:

```text
Documento: {chunk.source}
Área: {chunk.domain}

{chunk.context_text}
```

`context_text` ya aporta encabezados más evidencia. Puede repetir un encabezado
presente en el texto; se mantiene esa regla igual en ambos experimentos. No se
agrega ordinal ni nombre de estrategia al embedding. Solo se persiste su hash y
versión; Chroma `documents` contiene evidencia original, no el enriquecimiento.

La guía de Google recomienda normalizar dimensiones reducidas de 001. Se aplica
**L2 v1** a documentos y consultas, con norma estable mediante `math.hypot`, y se
registra la transformación. Chroma usa distancia **cosine**; no se interpreta como
probabilidad. Se rechazan cantidad incorrecta, dimensión incorrecta, vacío,
NaN, infinito, valores inválidos y vectores cero antes de persistir/consultar.

## Límites y tokenización: decisión provisional explícita

La API Developer y Vertex no son intercambiables. El SDK oficial declara
`auto_truncate` exclusivo de Vertex; no se envía ese campo al Developer API.
El soporte oficial de conteo para 001 sigue sin estar establecido universalmente:
la respuesta del mantenedor del SDK en
[issue 1541](https://github.com/googleapis/python-genai/issues/1541) indica que
`count_tokens` no está soportado para ese modelo. El loader local oficial tampoco
incluye 001. No se toma un tokenizer Gemma comunitario como equivalente certificado.
Ver [código oficial del SDK](https://github.com/googleapis/python-genai/blob/main/google/genai/models.py)
y [loader local](https://github.com/googleapis/python-genai/blob/main/google/genai/_local_tokenizer_loader.py).

- Se mantienen 80 palabras/overlap16 y secciones completas del Sprint 1. Cambiar
  a tokens ahora invalidaría el baseline y sus IDs.
- Se valida el **texto enriquecido final completo**: no vacío y como máximo
  1.024 bytes UTF-8 por entrada. Es una política conservadora con margen frente
  a 2.048 tokens, **no un tokenizer ni una garantía matemática de límite**.
  Corpus actual: máximos 807 bytes fixed, 725 structured, sin cambiar fuentes.
  Entradas mayores se rechazan; nunca se recortan localmente.
- `remote-count-v1` ofrece `models.count_tokens` para el mismo modelo y valida
  `total_tokens <= 2048`; si el endpoint lo rechaza, falla explícitamente sin
  enviar embeddings, sin saltarse validación y sin sustituir modelo. No se
  ejecutó ese conteo contra Google en esta sesión.
- La política predeterminada evita depender de una operación no soportada. Su
  limitación debe revisarse en el smoke real: no se certifica ausencia de
  truncamiento en el servicio remoto solo con pruebas fake. No cambiar a Vertex
  ni de modelo silenciosamente para disponer de conteo o `auto_truncate=False`.
- Se envía una entrada por petición: simplifica correspondencia y evita asumir
  límites conjuntos de un batch. No implica una recomendación de throughput.

Experimento futuro: tokenizer oficialmente compatible o nueva estrategia por
tokens con versión propia y offsets Unicode, evaluada por separado. Hasta
resolver la limitación de conteo, corpus más grande y producción requieren revisión.

## Persistencia y reproducibilidad

`PersistentClient`, `embedding_function=None` tanto al crear como al reabrir,
embeddings y `query_embeddings` siempre explícitos. No se descarga ni invoca el
modelo predeterminado de Chroma. Telemetría anonimizada deshabilitada.

Colecciones `nubbix_fixed_size_v2` y `nubbix_structure_aware_v2`. El manifiesto
canónico se guarda en metadata de la colección, junto con estado `building/ready`:

- hash de identidad de corpus completo (IDs documentales ordenados);
- estrategia, versión y parámetros;
- proveedor/modelo/dimensiones/tareas/normalización/política de límites/version;
- enriquecimiento, versión de pipeline, distancia;
- cantidad y hash ordenado de IDs, evidencia y metadatos de todos los registros.

Tuplas de parámetros/rutas se serializan como JSON en campos metadata escalares,
reversibles a `Chunk`. Se conserva hash del texto enriquecido. La consulta exige
el corpus local actual para comprobar compatibilidad y evidencia antes de llamar
al proveedor; no se soporta todavía consulta sin corpus presente.

Una configuración/corpus diferente se rechaza **antes de consumir API**, salvo
`--rebuild` explícito. Un índice idéntico ya verificado omite embeddings y escrituras.
Cada nueva ingesta valida primero todos los vectores, hace upsert por batches
según el límite de Chroma y verifica IDs/textos/metadatos/dimensiones antes de
marcar `ready`. Reabrir valida evidencia y vectores; no detecta corrupción finita
de un vector que conserve forma. `inspect` muestra manifiesto/estado/conteo sin API.

`--rebuild` elimina solo la colección seleccionada después de generar/validar
todos los nuevos embeddings; conserva la otra estrategia. No hay transacción
atómica para reconstrucción completa: un fallo durante escritura puede dejarla
en `building`; exige reconstrucción explícita, nunca se sirve como lista.
Un solo escritor por directorio; no hay coordinación concurrente entre procesos.
La verificación lee todo el índice, apropiado al corpus pequeño, no optimizado
para grandes volúmenes. Se cierra el cliente públicamente para liberar archivos
SQLite en Windows.

Fuentes: [PersistentClient](https://docs.trychroma.com/reference/python/client),
[configuración de colecciones](https://docs.trychroma.com/docs/collections/configure).

## Seguridad, costos y restricciones

`GEMINI_API_KEY` solo desde entorno; fuera del manifiesto, logs y repr de config.
Developer API explícito (`vertexai=False`), sin depender del flag Vertex del entorno.
Timeout 30 segundos y un intento por petición; sin retries automáticos que
oculten consumo. Errores de autenticación/autorización/cuota/modelo/API conservan
categoría y HTTP; cuerpos SDK y secretos no se propagan en mensajes públicos.

Una ingesta nueva requiere 21 peticiones de embedding fixed o 18 structured,
39 para ambas; consulta requiere 1. Conteo remoto estricto suma hasta una petición
por texto. El smoke temporal usa 18 documentos + 1 consulta. Las tarifas y cuotas
dependen de cuenta y nivel; no se prometen gratuidad ni cifras de costos.
Consultar [pricing](https://ai.google.dev/gemini-api/docs/pricing) antes de autorizar.
Nada de esto fue ejecutado contra Google; no se inspeccionaron credenciales reales.

`.env`, corpus e índices permanecen ignorados. Cualquier índice contiene texto
original y debe tratarse como dato local privado. `--index-dir` es configurable;
si se elige una ruta fuera de las ignoradas, el usuario debe excluirla de Git.

## Alternativas y evolución

- LangChain: descartado en este sprint por alcance y superficie innecesaria.
- OpenAI u otros modelos: no implementados; el contrato permitirá adaptar cuando
  exista decisión explícita, con un índice nuevo o reconstrucción.
- Sin normalización: descartado para dimensiones reducidas de 001 según guía.
- ID de colección con hash de cada configuración: conservaría múltiples
  experimentos automáticamente, pero se prefieren dos nombres estables y rechazo
  explícito; para conservar versiones usar distintos directorios locales.
- Embeddings enriquecidos guardados como documento: descartado porque mezclaría
  representación semántica y evidencia para citas.

Sprint 3 puede añadir BM25/fusión sobre los mismos chunks, luego evaluación con
golden dataset y `top_k` comunes. Aún no hay métricas de retrieval ni groundedness
ni estrategia ganadora. Resolver acceso/conteo reales antes de validar calidad.
