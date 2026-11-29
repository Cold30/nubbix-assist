# Auditoría técnica final — Sprint 6.4

Fecha: 2026-11-28. Alcance: código y archivos previstos para entrega, pruebas offline,
empaquetado y evidencia experimental. No se revisaron CVEs mediante un servicio
externo ni se probaron ataques reales contra el LLM. No hay refactors funcionales.

## Matriz

| Área | Evidencia | Evaluación y severidad | Corrección mínima / tratamiento |
|---|---|---|---|
| Arquitectura modular y POO | src/nubbix_assist/rag.py:22,53; indexing.py:11; generation.py:61; vector_store.py:29 | Sin bloqueante. Servicios, adaptadores y modelos con responsabilidades distinguibles; composición por constructor y Protocol permiten DIP y pruebas con dobles. | No refactorizar para la entrega. No se certifica SOLID como propiedad absoluta; es una valoración del diseño observado. |
| Separación de responsabilidades | context.py:17; rag.py:26; rag_models.py:9; generation_evaluation.py:286 | Adecuada para el tamaño del proyecto. P2: evaluador concentra orquestación, identidad, checkpoint, métricas y exportación; controlador usa atributos privados del SDK. | Documentar límites; no dividir módulos ni cambiar adaptadores en este cierre. |
| Excepciones de proveedores | generation.py:31,123; embeddings.py:130; judging.py:236; generation_evaluation.py:44 | Diagnósticos saneados; distingue API/transport/configuración, error de validación y abstención. Sin bloqueante observado. | Evitar imprimir tracebacks encadenados: GenerationError conserva __cause__, potencialmente sensible. CLI actual no lo imprime. |
| Contrato JSON y citas | rag_models.py:9; rag.py:26; judging.py:120,159 | Estricto, extra=forbid; citas reconstruidas desde chunks confiables; juicios literales rechazados sin imputación. P1: grounding/citation coverage solo acreditados en poblaciones válidas. | Publicar denominadores y rechazos; no presentar validación estructural como entailment. No flexibilizar el juez. |
| Prompt injection y documentos no confiables | prompts/rag-v1.md:3; generation.py:131; prompts/*judge-v2.md | P1, limitación explícita: sobre JSON, instrucciones y ausencia de herramientas reducen riesgo, pero no prueban resistencia semántica. Tests fake no son red-team real. | Mantener la limitación en documentación; no afirmar inmunidad ni ejecutar nuevas APIs. |
| Secretos y archivos sensibles | .gitignore:1; bootstrap.py:8; revisión de archivos seleccionados | .env, claves, índices y reportes completos excluidos de la copia de entrega. Resultado de escaneo en delivery-review.json. | No agregar logs arbitrarios, .env ni checkpoints completos. La revisión de entrega no es certificación del historial Git ni detector universal de secretos. |
| Dependencias y configuración | pyproject.toml:10; .env.example; bootstrap.py:8 | Instalación limpia, pip check e imports verificados. P2: transitivas y build backend no están fijados completamente. Default generativo difiere del modelo medido. | Conservar freeze de validación y modelos efectivos del benchmark; no afirmar disponibilidad futura del default ni bit-reproducibilidad. |
| Persistencia e índices | vector_store.py:37,48,54; indexing.py:22 | Chroma persistente, manifiestos, registros y estrategias separados. P2: records_hash no incluye valores vectoriales; se valida forma/valores finitos, no checksum de cada embedding. | No afirmar protección criptográfica de vectores. En una copia temporal, invertir un vector normalizado conserva is_current=True; originales intactos. Mejora fuera del cierre. |
| Checkpoints e identidad | generation_evaluation.py:69; scripts/sprint62_benchmark.py:95,123,369 | Hash de estado, identidad, prompts y prepared stages verificados; journal durable y lock en controlador. P2: hash no es firma; caída entre respuesta remota y persistencia puede dejar incertidumbre; runner genérico no tiene el mismo journal/lock operativo. | Preservar fuentes y archivos de recuperación; no editar identidades ni forzar resumes. Las APIs están cerradas; no se recomiendan nuevas llamadas. |
| Riesgos de comandos de evaluación | evaluation.py:188,303; generation_evaluation.py:310,408; scripts/sprint62_benchmark.py:428 | P1 operativo: runner genérico permite API con flag y no impone el limiter compartido; CLI index/query/ask Google consumen cuota. El cierre no es un bloqueo técnico de esos comandos. | Marcar comandos de API como históricos y no ejecutarlos. Para validación solo fakes/lexical. No agregar un nuevo mecanismo funcional de bloqueo. |
| Portabilidad | copia independiente sin .env, data/indexes o data/evaluation-reports iniciales; 253 tests + flujo fake | Aplicación, tests y comandos offline reproducibles. P1 documental: replay histórico y regeneración de artefactos desde reportes completos requieren fuentes ignoradas/rutas históricas; son herramientas de auditoría, no dependencias del runtime. | Entregar proyecciones, raws representativos, hashes y etiquetas; distinguir reproducción funcional de replay completo histórico. |
| Corpus y autocontención | .gitignore:25-29; tres originales; hashes del golden | Resuelto localmente: excepciones explícitas, archivos incluidos en copia y sin cambios de bytes. Autorización informada por el responsable del proyecto en Sprint 6.4. | Versionar únicamente cuando se autorice la operación Git; este cierre no hace staging. |
| Conversión de fin de línea y hashes | core.autocrlf=true; .gitattributes; sprint5b-evidence/manifest.json | P1 detectado y mitigado para la entrega nueva: Git puede convertir LF/CRLF e invalidar hashes de bytes. | Reglas -text solo para corpus autorizado, scripts nuevos y docs/academic; snapshot exacto de las 14 piezas históricas 5B más su manifiesto. Los históricos originales no cambian. |
| Calidad y cierre experimental | closure.md; comparison.json; closure-provenance.json | P1 para la evaluación: 49/54 Fixed-size, 156/162 acumulados, complete=false. No son fallos de generación imputables automáticamente. | Entregar el cierre con límites y decisión Structure-aware + Hybrid @3, sin más reintentos. |

## Reproducibilidad verificada

Se seleccionaron archivos tracked y untracked no ignorados mediante git ls-files,
incluidos los tres Markdown autorizados. Se copiaron sus bytes, sin .git, .env, venv,
índices, checkpoints ni reportes locales. La copia queda fuera del checkout auditado.
Se creó un entorno virtual Python 3.13.2 sin system-site-packages y se ejecutó el
setup documentado `python -m pip install -e .`. El primer intento encontró una
restricción de sockets del sandbox; el intento con acceso de red para paquetes
completó correctamente. No se llamaron APIs de IA.

- 253 tests aprobados, cero fallos, errores u omisiones; red bloqueada en proceso y
  procesos hijos del entorno de auditoría. No se sustituyeron dependencias con las
  del venv del desarrollador. Se usó la caché normal de paquetes cuando estuvo disponible.
- CLI de consola y `python -m nubbix_assist.cli`, imports y cinco prompts verificados.
- Se construyó wheel, se instaló sin dependencias en un destino separado y se
  verificaron imports desde ese destino, CLI y cinco prompts empaquetados. El corpus
  se entrega en el repositorio, no dentro del wheel; los comandos usan corpus-dir.
- Flujo offline: indexación fake de ambas estrategias, consulta híbrida @3, ask con
  generador fake, seis configuraciones de retrieval fake y evaluador de generación
  fake para ambas estrategias. Incluye respuesta positiva guionada con evidencia
  local real. Todo marcado como prueba funcional, no calidad de Google.
- pip check aprobado; logs y versiones concretas preservados. git diff --check y
  revisión de whitespace de archivos nuevos constan en delivery-review.json.

El sitio de guardia de red instalado temporalmente dentro del venv de auditoría
es instrumentación de verificación; no pertenece a los archivos de entrega.

## Bloqueantes y pendientes

No se identificó un P0 técnico de instalación o funcionamiento offline tras incluir
el corpus. El cierre experimental permanece parcial y debe exponerse como tal.
La visibilidad pública del repositorio fue consultada con metadatos de GitHub y
resultó public. Los cambios locales nuevos aún no están en el remoto: no se hizo
staging, commit ni push. La publicación de la versión final queda fuera de este turno.

Pendientes académicos/documentales: integrar estos resultados y decisión en la
versión final del README; acreditar una revisión humana del golden que realmente
ocurra; completar la declaración de uso de IA y controles humanos. Este cierre y
sus documentos fueron preparados con asistencia de IA y validaciones automáticas;
no se declara una revisión humana independiente inexistente. Limpiar frases futuras
de sprints anteriores durante la edición final, conservando sus informes históricos.
