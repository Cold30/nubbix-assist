# Evaluación real: procedimiento sujeto a autorización

Las ejecuciones del proyecto están cerradas. **No realizar más reintentos sobre
los benchmarks existentes.** Este documento describe únicamente cómo preparar
una futura evaluación nueva si el desarrollador la autoriza expresamente.
Ninguno de estos comandos fue ejecutado para redactar el README.

## 1. Autorizar alcance y presupuesto

Registrar modelos, preguntas, estrategia, top_k, dimensiones, prompts y un límite
de llamadas/costo aprobado. La indexación envía el corpus; retrieval real envía
preguntas; generación y jueces envían contexto y respuestas al proveedor.
El corpus está autorizado para publicación, pero eso no sustituye la autorización
para consumir APIs ni cuota. Configurar GEMINI_API_KEY localmente; nunca versionarla.

Antes de consumir cuota, este estimador es **offline** y no crea clientes ni salidas:

```powershell
python -m nubbix_assist.generation_evaluation --backend google --strategy structure_aware --modes hybrid --top-k 3 --candidate-k 20 --rrf-k 60 --token-policy remote-count-v1 --generator-model gemini-3.5-flash-lite --judge-model gemini-3.5-flash-lite --estimate-only
```

Para 30 preguntas/27 respondibles y un modo, la cota suma 30 generaciones, 57 juicios,
30 embeddings de pregunta y 30 conteos remotos: 147 llamadas, sin reintentos.
Es una cota, no una predicción de resultados; no incluye crear índices documentales.
Una indexación nueva de ambas estrategias requiere 39 embeddings y hasta 39 conteos.
No comparar el costo de este procedimiento sin importación con el benchmark cerrado,
que reutilizó explícitamente vectores de consulta.

## 2. Preparar índices compatibles en una ruta nueva

Solo tras la autorización anterior. Comandos PowerShell; reemplazar los destinos por
directorios nuevos. No usar --rebuild contra los índices o resultados históricos.

```powershell
$index = 'data/indexes/evaluacion-autorizada-nueva'
python -m nubbix_assist.cli --token-policy remote-count-v1 --index-dir $index index --strategy both
```

La CLI index no tiene flag --allow-api: elegir el proveedor Google ya puede consumir
cuota. No ejecutarlo como prueba de instalación. Modelo, dimensiones y política de
tokens deben coincidir con los manifiestos que usarán los evaluadores.

## 3. Evaluar con límites operativos comprobados

El runner genérico **no tiene un limiter compartido de 10 RPM**. No ejecutar las
plantillas siguientes en bloque si la cuota exige ese límite sin un control externo
previamente auditado. La aprobación debe especificar ritmo, presupuesto y manejo
de 429; no se promete que --max-attempts 1 controle RPM.

El [controlador histórico](../scripts/sprint62_benchmark.py) sí conserva limiter,
journal y liberación explícita; opera Fixed-size con cachés preparados, no es un
limitador genérico para todos los comandos. Su preparación requiere el checkpoint
fuente y hash listados en la [documentación operativa histórica](academic/sprint62/README.md).
Esas fuentes no forman parte de un clon limpio. No reanudar las corridas cerradas.

Plantillas de la CLI vigente, condicionadas a contar con ese control operativo:

```powershell
python -m nubbix_assist.evaluation --backend google --modes semantic lexical hybrid --ks 1 3 5 --index-dir $index --token-policy remote-count-v1 --allow-api --output data/evaluation-reports/retrieval-autorizado-nuevo
python -m nubbix_assist.generation_evaluation --backend google --strategy structure_aware --modes hybrid --top-k 3 --candidate-k 20 --rrf-k 60 --index-dir $index --token-policy remote-count-v1 --generator-model gemini-3.5-flash-lite --judge-model gemini-3.5-flash-lite --max-attempts 1 --allow-api --output data/evaluation-reports/generacion-autorizada-nueva
```

Para comparar chunking, repetir generación con --strategy fixed_size y **otro destino**.
Para una consulta real individual, también sujeta a autorización:

```powershell
python -m nubbix_assist.cli --token-policy remote-count-v1 --index-dir $index ask "¿Cuándo depositan el salario y cuándo puedo descargar el recibo?" --strategy structure_aware --mode hybrid --top-k 3 --candidate-k 20 --rrf-k 60 --model gemini-3.5-flash-lite
```

ask tampoco tiene --allow-api; por defecto usa el generador Google. El nombre de modelo
es el medido históricamente, sin garantía de disponibilidad futura.

## 4. Conservar resultados y límites

Guardar configuración, identidades, hashes, outputs originales y fallos; no reparar
quotes ni convertir juicios inválidos en cero o éxito. No modificar el golden para
adaptarlo a rankings o respuestas. El CLI puede devolver 2 con un reporte parcial.
Un resume exige identidad compatible; los hashes nuevos del evaluador impiden reanudar
checkpoints anteriores de generación. No editar hashes para forzar compatibilidad.

Los [resultados definitivos](academic/sprint64/closure.md) y sus complete=false siguen
siendo los únicos resultados declarados por el README. Cualquier corrida futura
necesita su propia evidencia y comparación, y no está autorizada por este documento.
