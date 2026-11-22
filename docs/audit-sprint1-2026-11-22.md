# Auditoría técnica Sprint 1 — 2026-11-22

## A. Resumen ejecutivo

**READY WITH WARNINGS** para comenzar Sprint 2. Se verificaron y corrigieron
contratos y casos límite del parser, sin deuda crítica detectada en el alcance
de segmentación local. Falta elegir modelo, conteo real de tokens y representación
de indexación antes de generar embeddings. No se declara estrategia ganadora.

Checkout auditado: `C:\Users\Matias\henry\nubbix-assist`. No se usó el checkout
histórico de `AI Engineering Lab/work/nubbix-assist`. Los cambios de Sprint 1
ya estaban presentes sin commit: README, decisions e init modificados; eliminación
de `data/corpus/README.md`; ADR, código y tests sin seguimiento. Se conservaron,
incluida esa eliminación preexistente. No se crearon commits, push ni PRs.

## B. Hallazgos

| Severidad | Archivo | Problema comprobado | Impacto | Resolución |
| --- | --- | --- | --- | --- |
| Media | `models.py` | `Chunk` aceptaba listas anidadas, parámetros duplicados y spans inválidos pese a `frozen=True` | Metadatos mutables o evidencia incoherente para citas futuras | Validación al construir; regresiones con `replace` y mutación |
| Media | `models.py` | Rutas no canónicas, `.` y controles/NUL aceptados | Alias de fuente; NUL permite ambigüedad del payload de identidad | Rechazo explícito de entradas ambiguas y tipos inválidos |
| Media | `chunking.py` | Encabezados hermanos consecutivos sin cuerpo quedaban unidos y atribuidos al último | Pérdida de la ruta del encabezado anterior en ambas estrategias | Sección propia para hermanos vacíos, conservando agrupación padre-hijo |
| Baja | `chunking.py` | No reconocía ATX vacío; `splitlines` interpretaba separadores Unicode como líneas Markdown; fence inválido con backtick en info string ocultaba encabezados | Secciones/contexto incorrectos fuera del corpus actual | Reconocimiento ATX vacío, líneas LF y regla del info string; regresiones |
| Advertencia | `chunking.py`, ADR | Palabras no equivalen a tokens; sección larga sin máximo | No garantiza límites del futuro modelo | Decisión provisional documentada; validar con modelo elegido antes de indexar |
| Advertencia | ADR | `context_text` todavía no fija la representación de embeddings; metadatos con tuplas anidadas | Derivados incompatibles si se cambia representación o se persiste sin adaptación | Documentar identidad de representación y adaptación en frontera de Chroma |
| Baja | ADR | Afirmación absoluta de ausencia de colisiones | Garantía mayor que la comprobada | Distinguir SHA-256 determinista de unicidad observada |

No se observaron bugs en el avance 64/overlap 16, cola final, cobertura de caracteres
no blancos ni conservación de las listas oficiales. Una sección larga se conserva
entera por diseño; no se introducen divisiones para forzar conteos.

## C. Cambios aplicados

- `src/nubbix_assist/models.py`: validar contratos sin añadir clases ni dependencias.
- `src/nubbix_assist/chunking.py`: corregir análisis ATX compartido y subir a v2
  ambas estrategias. Todos los IDs de chunks cambian; IDs documentales válidos,
  hashes y conteos del corpus se conservan. Regenerar derivados previos.
- `tests/test_chunking.py`: 9 pruebas nuevas que cubren fallos reproducidos,
  fronteras exactas, Unicode, igualdad LF/CRLF y sección larga.
- `docs/ADR-001-chunking.md`: contratos, hipótesis, evidencia, trade-offs y
  alternativas de tokenización con fuentes oficiales.
- `docs/decisions.md`, `README.md`: registrar auditoría/v2 y enlazar detalle.
- Este informe: evidencia y recomendaciones para revisión.

Se inspeccionaron también `corpus.py`, `inspect_chunks.py`, `__init__.py`,
`.gitignore` y los tres Markdown locales; no necesitaron modificación.

## D. Tests y verificaciones

Python **3.12.1**, sin instalaciones nuevas. En PowerShell, desde el repo:

```powershell
$env:PYTHONPATH = 'src'
$env:PYTHONDONTWRITEBYTECODE = '1'
python -B -m unittest discover -s tests -v
python -B -m nubbix_assist.inspect_chunks
git -c safe.directory=C:/Users/Matias/henry/nubbix-assist diff --check
Get-FileHash data/corpus/*.md
```

- Suite original: **17 aprobados, 0 fallidos, 0 omitidos**.
- Pruebas ampliadas contra código original: 26 métodos ejecutados, **25 fallos
  de aserción/subtests en 7 métodos**; reproducción intencional de los problemas.
  Se ejecutó `unittest discover -s .audit-sprint1-20261122/tests -v` desde el
  workspace, con `PYTHONPATH` al `src` original y `NUBBIX_CORPUS_DIR` al corpus real.
- Código corregido: **26 aprobados, 0 fallidos, 0 omitidos**, incluidos 3 tests
  de integración con el corpus. Se verificó primero una copia de trabajo sin corpus
  copiado, usando `NUBBIX_CORPUS_DIR`, y luego el checkout de destino.
- `python -m pytest -q`: no ejecutó tests porque `pytest` no está instalado.
  El proyecto documenta `unittest`; no se añadió dependencia innecesaria.
- Corpus completo ausente/incompleto y documento vacío fallan explícitamente;
  algoritmos sobre texto vacío devuelven cero chunks, como corresponde a su contrato.
- No se realizaron benchmarks, conteos reales de tokens, métricas de retrieval,
  llamadas de embeddings/LLM ni pruebas de Chroma. No están implementados.

## E. Resultados verificados del corpus

| Documento | Palabras | Fixed 80/16 v2 | Structure-aware v2 |
| --- | ---: | ---: | ---: |
| HR | 443 | 7 | 6 |
| IT | 449 | 7 | 6 |
| Finance | 448 | 7 | 6 |
| Total | 1340 | **21** | **18** |

Fixed-size cumple mínimo 20. Secciones de 43–95 palabras; colas fixed de 59, 65
y 64. No se presentan estas cifras como calidad de retrieval. El fixed puede
cortar reglas; el estructural conserva los grupos oficiales completos. El parser
no soporta todo CommonMark (por ejemplo Setext, HTML o contenedores complejos).

Los tres documentos originales permanecen idénticos byte por byte y excluidos de
Git. SHA-256 de bytes antes y después, coincidentes con los hashes normalizados
en estos archivos LF:

| Archivo | SHA-256 |
| --- | --- |
| hr_policies.md | `1233f34807badbc12fe2666fc3dbb44331fdb56e662fd8bfec9619a1315c78ee` |
| it_manual.md | `65f92df2e93fdb1777c4c1f8fa74b90e5af777e558cb861d5248ad2204bf2777` |
| finance_processes.md | `b8d558ced1f16eb5138f3609488edfb27ac83fa01e70a2764b47ba116f90ae99` |

Se inspeccionó el corpus local indicado; no se verificó contra una descarga
independiente de Henry ni se auditó su permiso de redistribución.

## F. Decisiones pendientes

1. Proveedor y modelo de embeddings: elegir antes de tokenizer y límites reales.
   OpenAI documenta `tiktoken` y encoding por modelo; Google documenta conteo
   compatible con modelos específicos. No intercambiar tokenizers entre proveedores.
   Ver fuentes en el ADR; no se seleccionó proveedor ni se enviaron datos.
2. Mantener por ahora palabras. Si se necesita conteo desacoplado, una función
   `count_tokens(text) -> int` identificada por modelo/tokenizer basta; segmentar
   en tokens exige además offsets correctos. No añadir una interfaz sin consumidor.
3. Mantener `text` como evidencia normalizada y `context_text` como representación
   candidata. No duplicar almacenamiento con aliases `raw_content`/`embedding_text`
   todavía; versionar y hashear el texto que efectivamente se indexe en Sprint 2.
4. Adaptar metadatos de tuplas a tipos admitidos por la versión elegida de Chroma,
   preservando rutas, versión, parámetros y posiciones del documento original.
5. Fijar corpus/configuración para golden dataset; evaluar ambos índices con las
   mismas preguntas y `top_k` en Sprint 3. Considerar etiquetas por fuente/span
   además de IDs de chunks para comparar estrategias de distinta segmentación.

## G. Recomendación para Sprint 2

Se puede comenzar la implementación de embeddings y Chroma persistente sobre
esta base, resolviendo primero modelo/tokenizer, representación y esquema de
persistencia. Mantener índices separados por estrategia/configuración e incluir
identidad de corpus, chunker, modelo y representación para detectar derivados
obsoletos. Validar límites del texto final y fallar explícitamente antes de enviar
si los excede; definir subdivisión si hace falta, sin truncar evidencia.

No hace falta elegir una estrategia ganadora para arrancar. Esta auditoría solo
valida Sprint 1: no certifica aún funcionamiento de embeddings ni persistencia.
