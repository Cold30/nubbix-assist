# Evidencia representativa de evaluación

Cierre 2026-11-27. Contenido local preparado para revisión y versionado; no se
ejecutaron commits o uploads. Los reportes completos siguen en sus ubicaciones
locales ignoradas. Esta selección evita redistribuir corpus completo, índices,
vectores o configuración secreta. Solo el raw terminal incluye el extracto mínimo
de política ya presente en el golden versionado. La calibración es sintética.

| Archivo | Tipo y propósito |
|---|---|
| sprint5a-results.json | Proyección de metadatos y agregados de las seis configuraciones; hash del reporte original |
| sprint5b-results.json | Proyección de identidad, agregados y métricas de las 60 preguntas; no incluye contexto completo |
| sprint5b-terminal-judgment.json | Raw exacto del único juicio inválido, hash, ruta y extracto necesario para explicar el rechazo |
| calibration-pilot.json | Copia exacta del piloto sintético real de cuatro casos y ocho juicios |
| recovery-lineage.json | Copia exacta de la procedencia del derivado y hashes originales |
| recovery-attempts.jsonl | Copia exacta del journal operativo: cinco tandas y 124 intentos, sin intentos inciertos |
| recovery-archived-stages.json | Copia exacta de los 48 errores 429 originales y el raw inicial inválido de FI04 |
| retry-archive-*.json | Copia exacta de los tres raws rechazados antes de la última tanda; nunca reemplaza la evidencia inicial |
| recovery-controller.py.txt | Snapshot exacto del controlador externo empleado; archivo documental, fuera del pipeline productivo |
| recovery-controller-tests.py.txt | Copia documental de sus 14 tests de regresión con reloj simulado |
| verification.json | Hashes de fuentes locales y comprobaciones offline del estado final |
| secret-review.json | Alcance y resultado de revisión de secretos de esta selección |
| manifest.json | SHA-256 de los archivos seleccionados; no confundir con hashes de las fuentes completas |
| validation.txt | Resultado de tests, pip check y git diff --check del cierre |

Las proyecciones conservan valores originales sin reparar respuestas o scores,
pero tienen bytes y hashes diferentes del reporte fuente. verification.json
identifica archivos originales por sus rutas locales y SHA-256. Las rutas locales
y nombres de usuario son procedencia, no credenciales. Los hashes de identidad
corresponden al código del experimento, no a la documentación actualizada después.

El resultado sigue siendo complete=false: 107/108 juicios válidos. La decisión de
cerrar no convierte el juicio faltante en éxito. No ejecutar más API para este cierre.
