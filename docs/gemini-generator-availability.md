# Disponibilidad del generador Gemini — alternativa configurable

Fecha: 2026-11-23. Estado: preparación y validación offline; disponibilidad real
para esta API key todavía pendiente. No se hicieron llamadas Google.

## Recomendación

Probar primero `gemini-3.5-flash-lite`. Su
[ficha oficial](https://aistudio.google.com/docs/models/gemini-3.5-flash-lite)
lo identifica como estable, con entrada/salida de texto y structured outputs,
orientado a ejecución de baja latencia y costo. Es una alternativa razonable para
responder sobre este corpus pequeño; esa adecuación es una inferencia de diseño,
no un resultado de evaluación del RAG. La calidad al combinar condiciones HR y
Finance aún debe comprobarse; no se afirma paridad con modelos de mayor capacidad.

El [catálogo oficial](https://aistudio.google.com/docs/models) también presenta
`gemini-3.6-flash` como alternativa estable. No se prueban ni seleccionan modelos
automáticamente. La familia 2.5 tiene restricciones de acceso para nuevos usuarios;
no se recomienda volver a ella como primera opción.

El [SDK Python documenta](https://googleapis.github.io/python-genai/#list-base-models)
`client.models.list()` y [structured output con Pydantic](https://googleapis.github.io/python-genai/#json-response-schema).
Se inspeccionó la implementación instalada de `google-genai==3.6.1`, conservando
su API `models.generate_content`, MIME JSON y `response_schema`. Las tres pruebas
con el modelo alternativo se serializan y procesan correctamente en el SDK real
usando HTTP simulado y sockets bloqueados. Esto no prueba aceptación del backend,
disponibilidad de la cuenta ni ausencia de errores transitorios.

El 503 de generación básica con 3.8 indica una falla de disponibilidad del servicio
en esa corrida; no prueba incompatibilidad del schema porque A no lo envía. El
400 del RAG anterior sigue sin una causa exacta confirmada. No se deben combinar
ambos errores como evidencia de un único defecto de contrato.

## Comandos manuales autorizados

Usar el intérprete del repo, con la clave existente en `.env` o entorno. Ejecutar
cada comando únicamente cuando se quiera autorizar esa operación de API:

```powershell
Set-Location 'C:\Users\Matias\henry\nubbix-assist'

# Catálogo visible para la clave: sin generación ni envío de documentos.
.\.venv\Scripts\python.exe -m nubbix_assist.diagnose_generation list-models --allow-api

# A: texto básico, sin structured output.
.\.venv\Scripts\python.exe -m nubbix_assist.diagnose_generation A --model gemini-3.5-flash-lite --allow-api

# B: mismo prompt/parámetros que A, JSON con answer:string.
.\.venv\Scripts\python.exe -m nubbix_assist.diagnose_generation B --model gemini-3.5-flash-lite --allow-api

# C: provider, prompt rag-v1 y GenerationOutput reales; fixture pequeño.
.\.venv\Scripts\python.exe -m nubbix_assist.diagnose_generation C --model gemini-3.5-flash-lite --allow-api
```

Cada prueba A/B/C usa un request y un intento; sin retries ni cambio automático de
modelo. El listado usa páginas de hasta 100 modelos y como máximo 3 requests
(configurable con `--max-pages 1..10`). Usa el catálogo de modelos base, conserva
solo IDs canónicos Gemini que declaran `generateContent`, y devuelve `pages` y
`truncated`. Si `truncated=true`, la ausencia de un modelo no es concluyente: repetir
manualmente con un límite mayor, por ejemplo `--max-pages 10 --allow-api`.
No imprime objetos completos, display names, descripciones, tokens de paginación,
cabeceras o credenciales. Listar un modelo **no demuestra** que la generación
funcione ni que JSON esté habilitado: B y C deben validarlo.

Todas las operaciones requieren `--allow-api`, incluido listado. Sin ese flag
se rechaza antes de cargar `.env` o construir un cliente. El catálogo solo necesita
credencial y no depende de que las variables generativas sean válidas.

## Configuración y validación RAG final

Para la primera prueba se recomienda `--model`, que tiene prioridad sobre entorno
y `.env`, manteniendo todos los demás parámetros actuales. Tras verificar A/B/C,
se puede reemplazar o agregar esta línea en `.env` con un editor local:

```dotenv
NUBBIX_GENERATION_MODEL=gemini-3.5-flash-lite
```

Se reutiliza `GEMINI_API_KEY`; no se cambia su valor ni se imprime. No se modificó
`.env` durante este trabajo. Se conservan temperatura 1.0, máximo 4096 tokens y
timeout 60000 ms (o los valores configurados actualmente). Si existe una variable
`NUBBIX_GENERATION_MODEL` exportada, prevalece sobre `.env`; `--model` prevalece
sobre ambas. Ejemplo de selección temporal desde PowerShell:

```powershell
$env:NUBBIX_GENERATION_MODEL = 'gemini-3.5-flash-lite'
```

Después de A/B/C, el siguiente comando real verifica el RAG completo, incluyendo
retrieval Google sobre el índice existente y `CitationValidator`:

```powershell
.\.venv\Scripts\python.exe -m nubbix_assist.cli smoke-rag-google --allow-api --model gemini-3.5-flash-lite --strategy structure_aware --mode hybrid --top-k 5
# Opcional: agrega validación de capacitación con HR + Finance.
.\.venv\Scripts\python.exe -m nubbix_assist.cli smoke-rag-google --allow-api --model gemini-3.5-flash-lite --include-cross-domain --top-k 5
```

No se reconstruyen índices ni embeddings documentales. El smoke sí consume
embeddings de consultas y generación. `ask --model gemini-3.5-flash-lite` ya estaba
soportado y conserva el contrato público Henry. A/B/C no sustituyen el smoke con
corpus e índices reales; C comprueba forma y referencias del fixture, no groundedness.

## Qué hacer con los resultados

- Si el listado no muestra el candidato, revisar `truncated`; no asumir inexistencia.
- Si A devuelve 503, no hay prueba de incompatibilidad JSON: es un fallo transitorio
  de esa solicitud. Evitar loops de cambio de modelo o retries ilimitados.
- A OK y B fallando HTTP 400 orienta a configuración JSON/API; revisar detalle técnico.
- A/B OK y C fallando exige inspeccionar schema real, sistema/envelope y detalles;
  no quitar restricciones a ciegas.
- A/B/C OK permite pasar al smoke real. Solo si este pasa se declara validada la
  integración generativa del Sprint 4 para esa configuración y cuenta.
- Fallos 401/403/429 requieren resolver autenticación, acceso o cuota; cambiar
  modelo no garantiza solucionarlos.

## Cambios y tests

Cambios acotados en `diagnose_generation.py`: quitar bloqueo a un único modelo,
aceptar `--model`/entorno, reportar el modelo realmente solicitado y agregar
listado limitado con el mismo SDK y sanitización existentes. Se actualiza la
documentación diferencial para retirar la restricción histórica a 3.8.

7 tests adicionales verifican modelo alternativo A/B/C con SDK real/HTTP simulado,
prioridad CLI/entorno/default, autorización y límites de listado, paginación y
redacción, fallos API, independencia de configuración generativa y rechazo de
identificadores inseguros. Suite completa: 131 tests aprobados (124 previos + 7).

No cambia el modelo predeterminado del provider ni `.env`. No hay cambios en
Pydantic, `CitationValidator`, embeddings, Chroma, BM25, RRF, chunking o corpus;
sin nuevas dependencias, frameworks, llamadas reales, commits o push.

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```
