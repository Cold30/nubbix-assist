# Golden retrieval v1

Archivo: `data/golden/retrieval-v1.json`. Versión: `golden-retrieval-v1`.

| Grupo | IDs | Preguntas |
|---|---|---:|
| HR | HR01–HR08 | 8 |
| IT | IT01–IT08 | 8 |
| Finance | FI01–FI08 | 8 |
| Dos documentos obligatorios | MX01–MX03 | 3 |
| Fuera del corpus | OO01–OO03 | 3 |
| Total | | 30 |

27 `answer` y 3 `abstain`. MX01 combina HR+Finance para capacitación;
MX02 IT+Finance para reemplazo en viaje y comprobantes; MX03 HR+Finance
para estipendio y modalidad del bono. Las tres abstenciones preguntan por
información ausente, aunque dos comparten vocabulario con políticas existentes.
La ausencia se estableció leyendo los tres originales completos; no es una
afirmación sobre políticas externas o sobre la realidad de la empresa.

Se incluyen categorías factual, paraphrase, technical, condition,
multiple_evidence, cross_document y out_of_corpus. Los enunciados y respuestas
de referencia se redactaron manualmente desde el corpus, sin llamar a modelos.

## Esquema y etiquetado

Cada registro tiene `id`, `question`, `expected_behavior`, `reference_answer`,
`category` y `evidence`. Una evidencia contiene `id`, ruta relativa `source`,
`quote` exacto y offsets `[start_char, end_char)` de caracteres Unicode, base
cero, sobre el texto original normalizado a LF. No son offsets de bytes.
El objeto `corpus` fija hashes SHA-256 de ese mismo texto. Los hashes no
dependen del chunking. Los IDs de chunks solo aparecen en resultados derivados.

Se seleccionaron líneas originales completas para preservar condiciones,
actores y plazos. La etiqueta puede incluir alguna cláusula adicional de esa
línea: es un criterio conservador explícito, no un ajuste posterior al ranking.
Cada unidad es obligatoria, sin alternativas OR. El validador verifica la
existencia, no la suficiencia semántica de la respuesta: esta requiere revisión
humana. No hubo segunda revisión independiente de etiquetas.

Al modificar el corpus, revisar preguntas/respuestas/evidencias y crear una
nueva versión; no reparar automáticamente offsets usando coincidencia difusa.
Una pregunta fuera del corpus lleva `reference_answer=null`, `evidence=[]` y
categoría `out_of_corpus`. No se incluyen respuestas supuestas.

## Uso y alcance

Desde la raíz: `python -m nubbix_assist.evaluation --modes lexical`.
El runner valida todos los hashes, quotes y spans, reconstruye ambos snapshots
y comprueba que todas las unidades sean recuperables por cada chunking antes
de evaluar. Ver metodología detallada en `docs/ADR-005-retrieval-evaluation.md`.
La suite usa fixtures sintéticos y fake, sin necesidad de Google. La evaluación
local contra los documentos reales se ejecuta por separado.

El archivo contiene extractos del corpus local; mantener el mismo criterio
de acceso y permisos de los originales antes de cualquier publicación.
No se publica ni envía este dataset a ningún servicio durante la evaluación
lexical/fake. En modo Google se envían las preguntas para sus embeddings.

Para Sprint 5B quedan disponibles IDs, respuestas de referencia, evidencia
multifuente y casos de abstención. Falta capturar respuestas RAG, definir el
contrato/rúbrica del juez y evaluar groundedness y abstenciones por separado.
