# Gemini — Diagnóstico diferencial HTTP 400

Fecha: 2026-11-23. Estado: pruebas manuales preparadas, validación offline completa;
causa del HTTP 400 real todavía no determinada. No se hicieron llamadas Google.

## Comandos exactos

En PowerShell, usando exactamente el intérprete/SDK instalados del repositorio:

```powershell
Set-Location 'C:\Users\Matias\henry\nubbix-assist'
# A: generación básica, sin MIME JSON ni schema
.\.venv\Scripts\python.exe -m nubbix_assist.diagnose_generation A --allow-api
# B: mismo prompt/parámetros que A, con MIME JSON y schema {answer: string}
.\.venv\Scripts\python.exe -m nubbix_assist.diagnose_generation B --allow-api
# C: adaptador, prompt rag-v1 y GenerationOutput reales con evidencia sintética pequeña
.\.venv\Scripts\python.exe -m nubbix_assist.diagnose_generation C --allow-api
```

Cada comando autoriza solo esa prueba, con una solicitud generativa y un intento
SDK. No hay modo `all`, consulta de modelos adicional, fallback, retries propios,
retrieval, indexación o acceso al corpus. Sin `--allow-api` se rechaza antes de
cargar `.env` o construir un cliente. No se ejecutaron estos comandos autorizados
en la validación del cambio. Las invocaciones autorizadas de tests usan mocks.

Actualización de disponibilidad: A/B/C ahora aceptan `--model` y
`NUBBIX_GENERATION_MODEL` para probar alternativas sin cambiar el default del
provider. `--model` prevalece sobre entorno/`.env`. Se agregó `list-models` con
`--allow-api` y paginación limitada; no se ejecuta automáticamente durante A/B/C.
Ver [alternativa configurable y comandos](gemini-generator-availability.md).
Se reutilizan `.env`, clave y variables generativas actuales. No se fuerza un
cambio de modelo ni de versión de API; el informe muestra la API resuelta por el
SDK (por defecto del SDK, salvo entorno). Timeout y tokens se conservan para que
la configuración común pueda explicar un fallo de las tres pruebas.

## Qué se inspeccionó

- `GoogleGenerationProvider`: Developer API (`vertexai=False`), timeout en ms,
  un intento, `models.generate_content`, sistema separado, JSON y Pydantic.
- `GenerationOutput`: objeto con `system_answer` string de longitud 1..12000,
  `cited_chunk_ids` lista de strings, `abstained` boolean; campos extra prohibidos.
- SDK instalado: `google-genai==3.6.1`; Pydantic `2.14.4`. No se instalaron ni
  actualizaron dependencias. Se usa el mismo `.venv` en los comandos.
- A y B usan exactamente el mismo prompt mínimo y parámetros; B solo añade MIME
  JSON y `MinimalAnswer`. C llama al provider de producción con prompt `rag-v1`,
  pregunta y un único chunk sintético. No cambia el contrato ni la arquitectura RAG.

La [ficha oficial del modelo](https://aistudio.google.com/docs/models/gemini-3.8-flash)
declara generación de texto y structured outputs. El
[SDK documenta Pydantic con generate_content](https://googleapis.github.io/python-genai/#json-response-schema).
Se verificaron las solicitudes serializadas de A/B/C mediante el SDK instalado y
`httpx.MockTransport`, con sockets bloqueados. Esto confirma compatibilidad local
y documental, no disponibilidad para la cuenta ni aceptación efectiva del backend.

Según [la documentación de structured outputs](https://aistudio.google.com/docs/structured-output#json-schema-support),
`minLength` y `maxLength` no se aplican en constrained decoding y se ignoran durante
normalización. No se deben culpar ni eliminar por su mera presencia. Pydantic
continúa verificándolos localmente. `additionalProperties=false` tampoco es un
defecto demostrado: el request actual se serializa, y la documentación contempla
esa propiedad. No se identificó todavía un defecto verificable que justifique
modificar el contrato o cambiar de modelo.

## Salida segura y etapas

Cada comando imprime un objeto JSON y retorna 0 en éxito, 1 en fallo. Campos:
`test`, `success`, `model`, `sdk_version`, `api_version`, `stage`, `category`,
`http_code`, `technical_details`. No muestra el texto generado.

Etapas posibles: `authorization_gate`, `configuration`, `client_setup`,
`prepare_request`, `sdk_generate_content`, `response_validation`, `client_cleanup`,
`complete`. La etapa `sdk_generate_content` incluye serialización, request y
procesamiento interno del SDK: sin HTTP no se afirma que el servidor recibió
la solicitud. Un fallo de validación local o respuesta vacía no es un HTTP 400.
El SDK puede validar la respuesta Pydantic dentro de esa etapa.

Ejemplo **simulado**, no resultado de Google real:

```json
{
  "test": "C",
  "success": false,
  "model": "gemini-3.8-flash",
  "sdk_version": "3.6.1",
  "api_version": "v1beta",
  "stage": "sdk_generate_content",
  "category": "configuration/invalid request",
  "http_code": 400,
  "technical_details": [{"type": "unknown_field", "keyword": "max_length"}]
}
```

Solo se admiten nombres conocidos del schema/configuración y tipos de error de
una lista permitida. Se extraen campos de `google.rpc.BadRequest.fieldViolations`
y palabras técnicas de mensajes SDK/Google. Nunca se copian el mensaje completo,
descripciones libres, valores, entradas Pydantic, cabeceras, claves o prompts.
Detalles no reconocidos se omiten: una lista vacía no prueba que no existan.
No habilitar logging HTTP/debug ni compartir tracebacks encadenados completos.

## Interpretación de todas las combinaciones

La tabla supone que F es HTTP 400 en `sdk_generate_content` y que se conserva
cuenta, modelo, API y configuración entre corridas. Si el error es 401/403/429,
500/503, red o validación de respuesta, atender primero esa categoría/etapa;
no atribuir un fallo de infraestructura al schema. Corridas independientes no
descartan cambios de cuota/servicio entre ellas.

| A | B | C | Lectura acotada |
| --- | --- | --- | --- |
| OK | OK | OK | El HTTP 400 original no se reproduce con entrada pequeña; revisar diferencias de contexto/request completo y entorno |
| OK | OK | F | Aislar lo específico de C: schema real, sistema o envelope/contexto; el campo técnico puede resolver cuál |
| OK | F | OK | Problema específico de B o variación entre corridas; el schema real sí funciona, no culpar structured output en general |
| OK | F | F | El añadido común JSON/schema es sospechoso; revisar API/configuración y detalle técnico antes de cambiar contrato |
| F | OK | OK | Modelo/acceso funcionan en B/C; revisar solicitud de texto simple y variación entre corridas |
| F | OK | F | B demuestra generación JSON mínima; A y C requieren revisar sus detalles por separado, sin causa común demostrada |
| F | F | OK | C demuestra soporte del request real pequeño; revisar lo común a A/B y variación entre corridas |
| F | F | F | El schema no es necesario para reproducir el problema: revisar parámetros comunes, API, cuenta/acceso/modelo antes del contrato RAG |

En C, `success=true` confirma request, forma y referencias del fixture, no
groundedness: una abstención bien formada también puede pasar. C cambia más
componentes que solo el schema respecto de B; B OK/C F no identifica por sí solo
una restricción culpable. Para precisar la causa, conservar la salida saneada
de cada comando y comparar `technical_details`, HTTP y etapa.

## Corrección mínima, solo cuando haya evidencia

No se cambió el provider ni el schema de producción. Si un resultado identifica
inequívocamente una keyword rechazada, proponer una proyección del schema de
transporte que retire únicamente esa keyword, manteniendo el modelo Pydantic y
su validación local. Tests requeridos: keyword ausente solo en wire, campos y
tipos obligatorios preservados, rechazo local de valores que incumplen la regla,
misma configuración/modelo y repetición autorizada de C. Si la causa es un
parámetro generativo/API incompatible, cambiar solo ese parámetro con test del
request serializado. No aplicar ambas correcciones a la vez ni cambiar el modelo
como primera reacción. Sin un campo concreto, la corrección sigue pendiente.

## Archivos y verificación

Solo se agregan `src/nubbix_assist/diagnose_generation.py`,
`tests/test_differential_generation.py` y este informe. No se cambian provider,
RAG, embeddings, Chroma, BM25, RRF, chunking, corpus o configuración existente.
14 tests offline nuevos cubren consentimiento individual, éxito A/B/C, equivalencia
A/B, uso del provider en C, errores simulados, detalles saneados, validación,
limpieza y serialización/respuestas HTTP 400 mediante el SDK real con transporte
simulado. Suite completa: 124 tests aprobados (110 previos + 14 nuevos).
No se hicieron llamadas reales a Google, commits ni push.

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```
