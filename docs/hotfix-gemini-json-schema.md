# Hotfix — JSON Schema de transporte Gemini

Fecha: 2026-11-23. Estado: corrección implementada y validada offline;
revalidación real pendiente. Sin llamadas Google, commits ni push.

## Causa raíz

Diagnóstico real informado por el usuario con `gemini-3.5-flash-lite`: A y B pasan;
C devuelve HTTP 400, campo `generation_config.response_schema`, keyword
`additional_properties`. Se corroboró localmente que el SDK instalado
`google-genai==3.6.1`, al recibir `response_schema=GenerationOutput`, serializa:

```json
{
  "responseSchema": {
    "additional_properties": false
  }
}
```

El ejemplo muestra solo el campo relevante. La conversión a la representación
Schema tipada produce esa keyword snake_case dentro del campo rechazado por la
API. El problema corresponde al transporte del schema; no exige relajar
`extra=forbid`, modificar el contrato de dominio o cambiar el modelo generativo.
La captura local confirma la representación enviada; el HTTP real lo aportó el
usuario. Los tests reproducen el rechazo mediante un servidor HTTP simulado.

## Cambio mínimo

En `GoogleGenerationProvider.generate`, reemplazar un argumento:

```python
response_mime_type="application/json",
response_json_schema=GenerationOutput.model_json_schema(),
```

No se envían ambos campos simultáneamente. El SDK instalado admite
`response_json_schema` y lo serializa como `responseJsonSchema`; se verificó con
su implementación real y transporte HTTP simulado. La
[documentación oficial del SDK](https://googleapis.github.io/python-genai/#json-response-schema)
documenta ese campo junto con MIME JSON.

Se envía el JSON Schema completo de Pydantic, sin proyección ni eliminación de
keywords: `additionalProperties=false`, campos requeridos, tipos y límites de
longitud se conservan exactamente. No fue necesario implementar un contrato de
transporte alternativo ni agregar dependencias, fallback o retries.

`RAGService` sigue ejecutando `GenerationOutput.model_validate_json(raw)` sobre
el texto recibido; no confía en `response.parsed`. `extra=forbid`, validación de
tipos/longitudes y `CitationValidator` permanecen sin cambios. La respuesta pública
Henry mantiene exactamente `user_question`, `system_answer`, `chunks_related`.
El diagnóstico C usa el mismo provider y automáticamente prueba el nuevo transporte.
El diagnóstico B conserva su schema mínimo y su ruta original para comparación.

## Tests ejecutados

Suite completa: **134 tests aprobados**, 131 existentes adaptados al campo nuevo
y 3 regresiones adicionales. SDK real `3.6.1`, HTTP simulado y sockets bloqueados:

1. La ruta vieja envía `responseSchema.additional_properties=false` y recibe el
   HTTP 400 simulado. La nueva envía exclusivamente `responseJsonSchema`, idéntico
   al schema original Pydantic, y procesa HTTP 200 simulado. No se retira la regla.
2. Incluso con HTTP 200, el flujo real SDK -> provider -> RAG rechaza campos extra,
   tipos incorrectos, campos ausentes y límites de longitud incumplidos.
3. Incluso con HTTP 200 y forma válida, `CitationValidator` rechaza IDs inventados.

Se actualizaron únicamente expectativas de transporte en los tests existentes;
se mantienen los tests de citas duplicadas/falsificadas, abstenciones y contrato
público. No se usan credenciales reales ni se ejecutan APIs.

```powershell
Set-Location 'C:\Users\Matias\henry\nubbix-assist'
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

## Revalidación real explícita

Con la clave existente en `.env` o entorno, ejecutar manualmente cada operación
solo cuando se quiera autorizar su consumo de cuota:

```powershell
Set-Location 'C:\Users\Matias\henry\nubbix-assist'

# Contrato generativo real, con fixture pequeño controlado.
.\.venv\Scripts\python.exe -m nubbix_assist.diagnose_generation C --model gemini-3.5-flash-lite --allow-api

# RAG completo, usando índice Google existente compatible.
.\.venv\Scripts\python.exe -m nubbix_assist.cli smoke-rag-google --allow-api --model gemini-3.5-flash-lite --strategy structure_aware --mode hybrid --top-k 5

# Opcional: incluye evidencia distribuida entre HR y Finance.
.\.venv\Scripts\python.exe -m nubbix_assist.cli smoke-rag-google --allow-api --model gemini-3.5-flash-lite --include-cross-domain --top-k 5
```

No se ejecutaron esas llamadas reales en este hotfix. El test offline comprueba
el request y el flujo de validación, no que el backend acepte el schema para esta
cuenta. C debe pasar antes del smoke. Un 503/429 debe diagnosticarse por separado;
no demuestra que siga el mismo problema de schema. Las citas válidas tampoco
prueban groundedness semántico.

## Archivos y alcance

- Cambio productivo: `src/nubbix_assist/generation.py` (solo argumento de schema).
- Expectativas actualizadas: `tests/test_sprint4.py`,
  `tests/test_generation_diagnostics.py`, `tests/test_differential_generation.py`.
- Nuevo: `tests/test_json_schema_transport.py`.
- Documentación: actualización puntual de `docs/ADR-004-rag-generation.md` y este informe.

Sin cambios en modelo predeterminado, `.env`, modelos Pydantic, validadores,
retrieval, embeddings, BM25, RRF, índices Chroma o corpus original.
