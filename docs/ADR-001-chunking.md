# ADR-001: modelos trazables y dos estrategias de chunking

- Fecha: 2026-11-21
- Estado: **provisional**, pendiente de revisión del usuario y comparación de retrieval.
- Alcance: segmentación local, sin proveedores externos ni índices.

## Contexto y evidencia

La consigna local del PI M2 exige dos estrategias y al menos 20 chunks con una
de ellas. Los tres Markdown provistos tienen 1340 palabras y 18 secciones `##`.
Separar indiscriminadamente cada línea rompería listas de licencias, instrucciones
ante robo y condiciones de reintegro. No se modifica el corpus para cumplir conteos.

Hashes SHA-256 del texto UTF-8 con saltos normalizados a LF:

| Fuente | SHA-256 |
| --- | --- |
| hr_policies.md | `1233f34807badbc12fe2666fc3dbb44331fdb56e662fd8bfec9619a1315c78ee` |
| it_manual.md | `65f92df2e93fdb1777c4c1f8fa74b90e5af777e558cb861d5248ad2204bf2777` |
| finance_processes.md | `b8d558ced1f16eb5138f3609488edfb27ac83fa01e70a2764b47ba116f90ae99` |

Se inspeccionaron los archivos locales identificados como corpus provisto; no
se cotejaron contra una descarga independiente de Henry.

## Decisión provisional

1. `Document` y `Chunk` son dataclasses inmutables, sin dependencias externas.
   Documento: ruta relativa POSIX, dominio HR/IT/Finance, texto y hash. El loader
   solo lee los tres nombres establecidos y falla si falta alguno o está vacío.
2. Fixed-size v2: **80 palabras, overlap 16 (20%)**, ventanas por documento,
   sin partir palabras, conservando el texto exacto entre límites. No agrega
   una cola contenida completamente en la ventana anterior. Produce **21** chunks.
   Esta escala es comparable a las secciones reales (43–95 palabras), y el overlap
   busca mitigar cortes. No se afirma que 20% sea óptimo; debe medirse.
3. Structure-aware v2: cuerpo completo por ruta de encabezados ATX (`#` a `######`),
   sin overlap ni límite artificial. Conserva introducciones, listas, reglas y sus
   condiciones dentro de cada sección; produce **18** chunks. Encabezados padres
   consecutivos sin cuerpo acompañan al primer cuerpo; los hermanos vacíos
   conservan su propia sección y ruta, incluidos títulos ATX vacíos (`""`). Los encabezados repetidos
   se distinguen por posición. Encabezados dentro de fences de código se ignoran.
4. `text` es siempre un substring exacto del documento normalizado. `heading_paths`
   registra todas las secciones intersectadas por el span; `context_text` antepone
   las rutas para facilitar lectura independiente. El prefijo de contexto no es
   parte de los offsets ni del conteo `word_count`; puede repetir un encabezado
   ya presente. Ambas estrategias exponen el mismo contrato.

## Identidad y citas

- `document_id`: SHA-256 de ruta relativa, dominio y hash del texto. No depende
  de la ruta absoluta del equipo ni de timestamps.
- `chunk_id`: SHA-256 de identidad documental, nombre y versión del algoritmo,
  parámetros, ordinal y span. Separa estrategias/configuraciones; se verificó
  unicidad en el corpus, sin prometer ausencia matemática de colisiones SHA-256.
- Metadatos: source, domain, document_id/document_hash, strategy/version,
  parameters, ordinal (base 0), start/end_char, start/end_line y heading_paths.
- Caracteres: índices Python Unicode, base 0, intervalo `[start_char, end_char)`.
  Líneas: base 1, ambos extremos incluidos. No son offsets de bytes del archivo.
- Un cambio de contenido invalida todos los IDs del documento: decisión
  conservadora para evitar etiquetas del golden dataset desactualizadas.
  Una modificación del algoritmo exige aumentar `strategy_version`.

## Validación y límites

26 tests pasan incluyendo 3 de integración real (no omitidos), verificados el
2026-11-22 con Python 3.12.1 y `python -m unittest discover -s tests -v`. Comprueban cobertura
de caracteres no blancos, slices y líneas, repetibilidad, separación de identidades,
overlap, mínimo 20 y conservación de grupos de reglas. Las fixtures sintéticas de
unidad no se usan como corpus. La lectura de las 18 secciones confirma que listas
y condiciones quedan juntas; fixed-size puede cortar frases y mezclar temas:
es la limitación del baseline que se medirá, no una mejora semántica.

No es un parser Markdown general: no interpreta Setext, HTML ni bloques Markdown
complejos; el corpus actual usa ATX simple. Un cuerpo grande se mantiene entero,
sin garantizar tamaño máximo para un futuro modelo. Un documento vacío da cero
chunks a nivel de algoritmo, pero el loader del corpus lo rechaza. El futuro
adaptador de vector DB deberá convertir metadatos anidados si el backend lo exige.

## Hipótesis de diseño y trade-offs

Conservar cada sección podría preservar mejor sus reglas relacionadas; agregar
rutas de encabezados podría ayudar a interpretar chunks aislados; el overlap
podría reducir pérdidas en límites. Son hipótesis, no resultados de retrieval.
El baseline puede mezclar temas y cortar frases; la variante estructural puede
superar el límite de un modelo futuro. Ninguna estrategia es ganadora todavía.

## Auditoría y contrato de texto (2026-11-22)

- `frozen=True` impide asignación normal; ahora se rechazan metadatos anidados
  mutables, parámetros duplicados, spans incoherentes, texto vacío y hashes con
  formato inválido. No es una barrera contra `object.__setattr__` o manipulación
  deliberada de internals de Python. El chunker garantiza el slice contra el
  documento; un `Chunk` aislado no puede autenticar evidencia sin ese documento.
- Las rutas deben ser POSIX relativas canónicas, sin alias (`a/./b`, `a//b`),
  ni controles. Se rechazan NUL en ruta/dominio para evitar ambigüedad en la
  identidad documental delimitada por NUL. Los IDs de documentos válidos siguen
  iguales. Los hashes se calculan tras normalizar LF en memoria, sin tocar archivos.
- La corrección del parser compartido incrementa ambas estrategias a versión 2:
  cambian todos los IDs de chunks, aunque el corpus conserve spans y conteos.
  Regenerar cualquier derivado local de v1 antes de comparar o indexar.
- `text` cumple el rol de `raw_content`: evidencia exacta del texto normalizado,
  con acentos y espacios interiores intactos. Fixed-size cubre todo carácter no
  blanco; omite blancos exteriores y, con overlap cero, los que separan ventanas.
  No reconstruye byte por byte un original CRLF; posiciones son sobre `Document.text`.
- `context_text` es candidato a `embedding_text`, sin almacenarlo duplicado ni
  elegirlo aún para indexar. Si se usa, su versión y hash deben acompañar al índice:
  cambiar esa representación no cambia actualmente `chunk_id`. Mantener evidencia
  y texto enviado al modelo separados. No se añade una clase metadata: los campos
  tipados existentes bastan; Chroma requerirá adaptar tuplas anidadas a valores
  compatibles en su frontera de persistencia, sin perder rutas ni parámetros.
- ATX vacío, hermanos sin cuerpo, separadores Unicode y fences con info string
  inválido tienen regresiones. El parser sigue siendo deliberadamente limitado,
  sin prometer conformidad CommonMark general.

## Tokenización: investigación y decisión provisional

Se mantiene el conteo por palabras sin nuevas dependencias. 80 palabras no son
80 tokens ni garantizan caber en un modelo; tampoco una proporción estimada
palabra/token permite certificar límites, especialmente con español y Markdown.

| Alternativa | Condición y siguiente paso |
| --- | --- |
| OpenAI + `tiktoken` | Elegir encoding compatible con el modelo; la guía oficial indica `cl100k_base` para embeddings de tercera generación. Contar el texto final, incluidos encabezados, antes de enviar. |
| Google | Usar el tokenizer o servicio de conteo compatible con el modelo y producto elegidos. Google documenta `count_tokens`; no asumir que cualquier modelo de embeddings expone el mismo método. Verificar soporte concreto y límites antes de integrar. |
| Estimación por palabras/caracteres | Útil solo para inspección local; no reemplaza la validación con el tokenizer del modelo. |

Si el proveedor elegido lo requiere, una función inyectable
`count_tokens(text: str) -> int` con identidad de modelo/tokenizer bastará para
validar límites sin acoplar chunkers a un SDK. Contar no devuelve fronteras de
tokens: migrar ventanas a tokens también requiere segmentación y offsets Unicode
correctos. No se implementa una interfaz sin consumidor real ni se mide tokenización
en esta auditoría. Las secciones largas necesitarán una política explícita antes
de embeddings; nunca truncamiento silencioso. Fijar unidad, tokenizer, representación
y versión para ambos índices y comparar luego con el mismo golden dataset y `top_k`.

Fuentes oficiales consultadas el 2026-11-22, sin enviar corpus ni llamar APIs:
[OpenAI embeddings](https://developers.openai.com/api/docs/guides/embeddings),
[Google tokens](https://ai.google.dev/gemini-api/docs/tokens),
[Google embeddings](https://ai.google.dev/gemini-api/docs/embeddings),
[CommonMark ATX](https://spec.commonmark.org/0.31.2/#atx-headings).

## Alternativas y revisión pendiente

- Tokens de un tokenizer concreto: aplazado hasta elegir embeddings; palabras
  ofrecen una comparación reproducible sin acoplar esta etapa a un proveedor.
- Subdividir secciones o agrupar reglas: no es necesario para el corpus actual;
  evitar cortes arbitrarios solo para forzar 20 en ambas estrategias.
- IDs por ordinal solamente: descartado porque ocultarían cambios de corpus/configuración.
- Revisar **80/16**, identidad sensible a todo el documento y uso de `context_text`
  antes de construir el golden dataset y los índices. La representación que se
  indexe debe fijarse y versionarse antes de medir.
- Elegir estrategia final únicamente con el mismo golden dataset y `top_k`,
  midiendo precision/recall. Estos conteos no sustituyen esa comparación.
