# Hotfix — Diagnóstico generativo Gemini

Fecha: 2026-11-23. Alcance: solo adaptador generativo, tests y este informe.

## Hallazgo confirmado

El handler anterior reemplazaba códigos no contemplados por `API failure`, no
mostraba HTTP y usaba `raise ... from None`. Esto ocultaba la causa original.
El mensaje reportado corresponde a un APIError con código fuera del mapeo previo;
no permite distinguir 400 de 500/503 u otro HTTP. No es evidencia de una falla de
embeddings, Chroma, chunking o retrieval.

## Cambio

`GenerationError` conserva `category`, `http_code`, `retryable` y la excepción
original en `__cause__` mediante `raise ... from exc`. La salida pública contiene
solo texto estático y un código entero HTTP válido, nunca el mensaje libre de
Google, status arbitrario, cuerpo de respuesta, prompts, claves o cabeceras.

| HTTP | Categoría pública | Interpretación |
| --- | --- | --- |
| 400 | configuration/invalid request | Request o configuración incompatible; requiere investigar parámetros/schema/modelo |
| 401 | authentication | Autenticación |
| 403 | authorization/permissions | Permisos o restricciones de acceso |
| 404 | model unavailable/not found | Modelo/recurso ausente o no disponible para esa API/cuenta |
| 429 | quota/rate limit | Cuota o límite de frecuencia |
| 500 | transient server error | Posible falla transitoria del servidor |
| 503 | transient service unavailable | Posible indisponibilidad transitoria |

HTTP 400 con ErrorInfo estructurado de tipo Google y reason `API_KEY_INVALID` o
`API_KEY_EXPIRED` se clasifica como autenticación. No se infiere desde texto libre.
Otros códigos conservan el número con categoría genérica; código ausente/inválido
se presenta como `HTTP unavailable`. Fallos locales ValueError/TypeError del SDK
se distinguen como configuración, con HTTP ausente. Excepciones desconocidas
permanecen como transport/SDK: no se asegura que sean errores de red o reintentables.
`retryable` marca 429/500/503 como candidatos a evaluar; no agrega retries automáticos
y una cuota agotada puede necesitar intervención en lugar de esperar.

Los tracebacks encadenados pueden contener información sensible en la causa SDK.
Se conservan en memoria para inspección interna; no se agregan logs ni volcado
automático a archivos. El CLI continúa imprimiendo solo `str(GenerationError)` por
stderr, status 1 y stdout vacío. No compartir un traceback completo sin revisión.

Ejemplos de nueva salida:

```text
Error: Google generation configuration/invalid request (HTTP 400)
Error: Google generation transient service unavailable (HTTP 503)
```

## Compatibilidad y validación

Se conserva SDK `google-genai==3.6.1`, modelo y configuración existentes.
La [documentación SDK](https://googleapis.github.io/python-genai/#json-response-schema)
ejemplifica `models.generate_content`, `response_schema` Pydantic y MIME JSON con
`gemini-3.8-flash`; su [ficha oficial](https://aistudio.google.com/docs/models/gemini-3.8-flash)
declara structured outputs. No se encontró incompatibilidad documental.

Se agregó un test con el SDK real y `httpx.MockTransport`: serializa el request,
schema Pydantic, temperatura, límite de salida, separación del sistema y ruta del
modelo, y procesa una respuesta simulada. Todos los sockets están bloqueados.
Esto prueba compatibilidad local del SDK, no que el backend acepte el request,
que el modelo esté habilitado para la cuenta o que la cuota esté disponible.

8 tests nuevos cubren códigos, categorías, encadenamiento, sanitización, claves
inválidas HTTP 400, detalles malformados, configuración local, transporte y CLI.
Suite completa: 110 tests aprobados (102 existentes + 8 nuevos).
Sin llamadas Google, commits ni push. Los subsistemas fuera de alcance permanecen
sin cambios. Sigue apareciendo el DeprecationWarning previo de Chroma.

## Diagnóstico real pendiente

La pérdida de diagnóstico sí era un problema de nuestro código y está corregida.
La causa del smoke no se puede atribuir todavía a nuestro request, configuración
de cuenta o servicio: se debe repetir una prueba real y observar el HTTP saneado.

Para aislar generación, ejecutar manualmente desde PowerShell (consume cuota y
envía pregunta/evidencia a Google; no se ejecutó durante este hotfix):

```powershell
Set-Location 'C:\Users\Matias\henry\nubbix-assist'
.\.venv\Scripts\python.exe -m nubbix_assist.cli ask '¿Cuántos días corresponden por matrimonio?' --mode lexical --generator google
```

Usa el modelo efectivo configurado en entorno/`.env` y BM25 local para excluir
embeddings y Chroma de la prueba. No reconstruye índices. Si se quiere repetir
el smoke completo después, requiere índice Google compatible y permiso explícito:

```powershell
.\.venv\Scripts\python.exe -m nubbix_assist.cli smoke-rag-google --allow-api --strategy structure_aware --mode hybrid --top-k 5
```

Si vuelve HTTP 400 sin razón estructurada específica, el diagnóstico público no
afirma un parámetro culpable: la causa interna conserva el detalle para inspección
controlada. No se agrega un modo debug que exponga respuestas SDK completas.
