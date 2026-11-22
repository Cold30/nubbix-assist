# nubbix-assist

Proyecto Integrador M2 de AI Engineering de SoyHenry: asistente de documentación interna con RAG.

## Estado

Primera etapa implementada: modelos `Document`/`Chunk`, carga local del corpus,
dos estrategias de chunking, inspección por comando y tests. No hay embeddings,
vector DB, recuperación ni generación. La inspección no es la ingesta completa
exigida para la entrega final.

## Uso local

Python 3.11 o superior; sin dependencias de ejecución adicionales. Desde la raíz
del repositorio en PowerShell:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
$env:PYTHONPATH = (Join-Path $PWD 'src')
python -m unittest discover -s tests -v
python -m nubbix_assist.inspect_chunks
python -m nubbix_assist.inspect_chunks --strategy fixed_size --size-words 80 --overlap-words 16
python -m nubbix_assist.inspect_chunks --strategy structure_aware --show-chunks
```

`--corpus-dir` permite otra ubicación. `--show-chunks` incluye texto y metadatos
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

26 tests pasan con los tres documentos locales (auditoría 2026-11-22): cobertura del texto, overlap,
IDs reproducibles, posiciones, encabezados, listas y condiciones completas,
errores de carga y mínimo de chunks. Los tests unitarios usan ejemplos sintéticos
mínimos exclusivamente para verificar algoritmos; no agregan corpus empresarial.
Los tres tests de integración se omiten explícitamente si no hay corpus local;
puede indicarse otra ubicación con `NUBBIX_CORPUS_DIR`. Una carga incompleta falla.

Ambas estrategias usan versión 2 tras corregir el parser compartido: regenerar
IDs de chunks de v1. No cambian los hashes documentales ni los conteos del corpus.
Ver [informe de auditoría](docs/audit-sprint1-2026-11-22.md) y el ADR para hallazgos,
contratos, límites de tokenización y decisiones antes de Sprint 2.

## Organización y relación con M1

`src/nubbix_assist/` contiene modelos, carga, segmentación e inspección;
`tests/` contiene pruebas; `docs/` contiene decisiones. `data/corpus/` conserva
fuentes locales; `data/processed/` queda reservado para derivados locales.

Repositorio independiente de [nubbix-ai-triage](https://github.com/Cold30/nubbix-ai-triage),
con historial propio, sin fork ni submódulos. No se copió código de M1.

Asistencia de IA en esta etapa: se pidió inspeccionar el checkout y los tres
documentos, implementar modelos y dos chunkers con trazabilidad y tests, sin
inventar corpus ni incorporar LLM/embeddings/vector DB. La inspección llevó a
conservar secciones completas y proponer 80/16 como baseline pendiente de evals.
