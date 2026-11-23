# Sprint 4 — Informe de implementación

Fecha: 2026-11-23. Checkout: `C:\Users\Matias\henry\nubbix-assist`.
Base inspeccionada: `5a7b7ae3c54cbde441d6aed3842608d87e4a13a4`, árbol limpio.

## 1. Veredicto: READY WITH WARNINGS

Implementado y verificado offline. Integración generativa real con Google pendiente:
no se realizaron llamadas Google, consumo de cuota, commits ni push.

## 2. Arquitectura

`Retriever -> ContextBuilder -> GenerationProvider -> Pydantic -> CitationValidator -> RAGResponse`.
Se reutilizan BM25, SemanticRetriever y HybridRetriever/RRF; Protocols pequeños
desacoplan servicio de Chroma y SDK. Contexto determinista, políticas sin recortes
internos, IDs validados y citas reconstruidas desde retrieval. Prompt versionado
`rag-v1`. `RAGRun` separa diagnóstico de los tres campos públicos Henry.

## 3. Archivos

Modificados: `.env.example`, `pyproject.toml`, `README.md`, `src/nubbix_assist/cli.py`.
Agregados: `src/nubbix_assist/context.py`, `generation.py`, `rag.py`, `rag_models.py`,
`prompts/rag-v1.md`, `tests/test_sprint4.py`, `docs/ADR-004-rag-generation.md` y este informe.
No se modifican documentos originales ni implementaciones de Sprints 1–3 fuera
de la extensión del CLI y dependencias/configuración compartidas.

## 4. Generador

`gemini-3.8-flash`, listado estable y con structured outputs en documentación
oficial consultada, sin prueba autenticada para esta cuenta. SDK `google-genai==3.6.1`.
Pydantic `2.14.4` declarado directamente. Temperatura 1.0, salida máxima 4096 tokens,
timeout SDK 60000 ms y un intento. Variables `NUBBIX_GENERATION_MODEL`,
`NUBBIX_GENERATION_TEMPERATURE`, `NUBBIX_GENERATION_MAX_TOKENS`,
`NUBBIX_GENERATION_TIMEOUT_MS`; `--model` prevalece.
Fuentes y decisiones: [ADR-004](ADR-004-rag-generation.md).

## 5. Ejemplos JSON con fake

Ejecutado offline con BM25 y fake guionado. Evidencia **sintética de test**, no son
políticas oficiales ni evidencia de calidad de Gemini; los IDs se generan desde
los fixtures y las citas se reconstruyen por el pipeline real:

```json
{
  "user_question": "¿Cuál es el crédito de capacitación y cómo lo rindo?",
  "system_answer": "El crédito anual es USD 500. La factura se rinde en ExpenseHub dentro de 30 días.",
  "chunks_related": [
    {
      "chunk_id": "chk_c08b2a0875924db3e6b2ebc2551d2d4ed0fd3cb187e10a71da6dd4b696727029",
      "source": "fixtures/hr.md",
      "text": "Crédito de capacitación: USD 500 anuales."
    },
    {
      "chunk_id": "chk_61ed9747741ca3515f58bbe0600b7aded7f31198740d59e8b73e8202f2af98a9",
      "source": "fixtures/finance.md",
      "text": "Capacitación: rendir factura en ExpenseHub dentro de 30 días."
    }
  ]
}
```

Fake por defecto, o recuperación sin resultados:

```json
{
  "user_question": "¿Existe una política para viajes a Marte?",
  "system_answer": "No encontré información suficiente en la documentación disponible para responder esa consulta.",
  "chunks_related": []
}
```

El fake por defecto siempre se abstiene: no se interpreta como juicio sobre el corpus.

## 6. Validación ejecutada

- Baseline: 76 tests previos aprobados.
- Sprint 4: 26 tests nuevos aprobados.
- Suite completa: 102 tests aprobados, cero fallos, cero skips con corpus local.
- `python -m pip check`: sin dependencias rotas.
- Wheel construido con setuptools local del runtime; contiene el prompt y excluye
  corpus/credenciales. El entorno del proyecto no tenía setuptools: el primer
  intento sin aislamiento falló; se resolvió sin instalaciones ni red utilizando
  el backend local. Importación y lectura del prompt desde wheel verificadas.

Comando de tests: `.venv\Scripts\python.exe -m unittest discover -s tests -v`.
Los nuevos tests y los de adapters bloquean sockets; no usan Google real. Cubren
contexto/límites, citas correctas/inventadas/duplicadas/falsificadas, JSON inválido,
campos/tipos, abstenciones, fallas de retrieval/generador, preguntas vacías,
evidencia HR + Finance, inyección simulada, aislamiento de estrategias, CLI,
Chroma persistente temporal, red/cuota/auth y autorización del smoke.
Existe un DeprecationWarning previo de configuración legacy de Chroma; no falla.
Las pruebas fake de inyección verifican límites estructurales, no seguridad semántica.

## 7. Estado real

No ejecutado. Documentación del SDK revisada, request nativo comprobado con mocks,
retrieval y persistencia probados con Chroma real temporal y embeddings fake.
Eso no equivale a validar el modelo, cuota ni groundedness con Google real.

## 8. Riesgos y límites

Citas válidas no prueban respaldo semántico. Alucinaciones, prompt injection,
condiciones separadas por chunking, evidencia omitida por top-k/presupuesto y
conflictos documentales siguen siendo posibles. Omisiones se informan y no se
corta texto. Disponibilidad y tokens de razonamiento/salida requieren smoke real.
El contrato público no expone estado de abstención; se conserva internamente.

## 9. Smoke opcional explícito

Desde el checkout, con `.env` configurado e índice Google existente compatible:

```powershell
.\.venv\Scripts\python.exe -m nubbix_assist.cli smoke-rag-google --allow-api --strategy structure_aware --mode hybrid --top-k 5
.\.venv\Scripts\python.exe -m nubbix_assist.cli smoke-rag-google --allow-api --include-cross-domain --top-k 5
```

Ejecutar estos comandos autoriza consumo real para esa corrida. Sin `--allow-api`
el smoke rechaza antes de crear providers. No genera embeddings documentales ni
reconstruye índices. Comprueba matrimonio (10 días corridos), JSON y citas; la
opción adicional exige HR + Finance y 500/ExpenseHub/30 en la respuesta sobre
capacitación. Stdout mantiene JSON Henry; resultado del smoke por stderr.
Los checks de palabras son limitados y no reemplazan evaluación semántica.

## 10. Sprint 5

Contratos y diagnóstico disponibles para golden dataset y evaluación separada
de retrieval/groundedness offline. Registrar prompt/modelo/configuración, modo,
estrategia/manifiesto, top-k, evidencia suministrada/omitida y abstención por corrida.
No se implementan dataset, métricas ni segundo LLM en este sprint.
