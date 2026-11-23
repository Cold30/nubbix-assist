# Hotfix — Aislamiento y reproducibilidad de tests

Fecha: 2026-11-23. Base local verificada: `39ecd04e00052cd30b324818d23a6adc48c8468f`.
Antes del cambio, el único archivo pendiente era `.env.example`.

## Causa raíz y corrección

`GoogleGenerationProvider(config=None, client=...)` obtiene configuración mediante
`GenerationConfig.from_env()`, que lee `os.environ`, incluyendo
`NUBBIX_GENERATION_MODEL`. El provider no carga `.env` por sí mismo: el bootstrap
del CLI carga el archivo y puede incorporar esas variables al proceso.

El test `test_native_schema_and_separate_system_instructions` construía el provider
sin configuración explícita y comparaba el modelo contra `gemini-3.5-flash-lite`.
Reproducido antes del hotfix: falla con entorno 3.8, pasa con entorno 3.5, sin leer
`.env` ni usar credenciales. Cambiar la constante esperada solo invertía la
dependencia del entorno.

Ahora ese test inyecta `GenerationConfig` con modelo, temperatura y tokens de
prueba, y comprueba los valores realmente enviados al SDK. El modelo elegido es
un identificador sintético; el cliente es un mock. No prueba disponibilidad cloud.
Los otros tests unitarios de adapter/diagnósticos también reciben configuración
explícita. No cambió el código productivo, su modelo default ni sus prioridades.

Dos regresiones nuevas comprueban:

1. La configuración explícita prevalece aunque el entorno tenga tres modelos
   distintos y parámetros numéricos inválidos; `from_env()` no debe invocarse.
2. Sin configuración explícita, el provider respeta un entorno controlado o usa
   el default ante ausencia de variables; no debe cargar `.env` implícitamente.

## Auditoría y límites

| Dependencia | Hallazgo y tratamiento |
| --- | --- |
| `.env` del desarrollador | Algunos tests CLI de Sprints 2 y 3 llamaban el bootstrap real. Se mockea `load_local_env` en esas pruebas, evitando lectura y contaminación entre tests. Los tests dedicados al bootstrap conservan `.env` sintéticos temporales. |
| Variables de generación | Pruebas de adapter usan inyección; clases CLI/diagnósticos controlan las cuatro variables mediante `patch.dict` con restauración. Los tests que verifican precedencia sobreescriben ese entorno de forma intencional. |
| Credenciales | SDK con clientes mockeados o HTTP simulado y claves ficticias. Matriz ejecutada con GEMINI_API_KEY/GOOGLE_API_KEY vacías y sockets bloqueados. |
| Directorio actual | Rutas de corpus de integración resueltas desde el archivo de test o NUBBIX_CORPUS_DIR. El test de reapertura entre procesos ejecuta desde un directorio temporal, con PYTHONPATH absoluto y dotenv desactivado en los hijos. |
| Índices persistentes | Tests usan Chroma real en directorios temporales, incluidos reapertura y procesos separados. No consultan índices de desarrollo. |
| Corpus oficial | Dependencia de integración intencional y existente, local/opcional. Si no está, se omiten explícitamente los tests correspondientes; no se inventa ni publica corpus para CI. |

El test de subprocess también recibe credenciales vacías. Los tests de bootstrap
ya usaban un checkout temporal, entorno limpio, restauración de cwd y claves
ficticias; no se refactorizaron. No se agregó una clase base ni un framework de
fixtures que oculte el comportamiento que se está probando.

## Verificación

Suite ampliada: **136 tests** (134 anteriores + 2 regresiones).
Se ejecutó una matriz en procesos independientes, sin credenciales reales:

| Configuración | Directorio | Resultado con corpus local |
| --- | --- | --- |
| NUBBIX_GENERATION_MODEL ausente | Raíz del checkout | 136, OK |
| gemini-3.8-flash | Raíz del checkout | 136, OK |
| gemini-3.5-flash-lite | Directorio temporal ajeno al repo | 136, OK |
| ci-model-sentinel y temperatura/tokens/timeout inválidos | Raíz del checkout | 136, OK |

En la copia de preparación se agregó además un `.env` sintético con valores
inválidos como control: la matriz pasa sin depender de ese archivo. Ese fixture
no se entrega al repo ni reemplaza el `.env` real. El launcher verifica que las
variables de generación y credenciales queden iguales antes y después de la suite.
Sin corpus oficial: `Ran 133 tests`, `OK (skipped=3)`, confirmando las omisiones
intencionales de CI; eso no equivale a validar los documentos oficiales. Las
corridas 3.8 y 3.5 se repiten en el checkout solicitado después de aplicar el cambio.

No se hicieron llamadas Google. Continúa el DeprecationWarning previo de Chroma;
no es un fallo de aislamiento ni de la suite.

Para repetir dos configuraciones desde PowerShell en una sesión de pruebas:

```powershell
Set-Location 'C:\Users\Matias\henry\nubbix-assist'
$env:PYTHONPATH = (Join-Path $PWD 'src')
$env:GEMINI_API_KEY = ''
$env:GOOGLE_API_KEY = ''
$env:PYTHON_DOTENV_DISABLED = '1'
$env:NUBBIX_GENERATION_MODEL = 'gemini-3.8-flash'
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
$env:NUBBIX_GENERATION_MODEL = 'gemini-3.5-flash-lite'
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

Usar una sesión desechable o restaurar las variables al terminar. El control
adicional con `.env` inválido se hizo en staging sin desactivar dotenv globalmente.

## Archivos modificados

- `tests/test_sprint4.py`: inyección, dos regresiones y entorno del CLI controlado.
- `tests/test_generation_diagnostics.py`: configuración explícita y comparación
  del modelo enviado contra la configuración inyectada.
- `tests/test_differential_generation.py`: entorno de generación controlado por test.
- `tests/test_sprint2.py`: bootstrap mockeado; entorno/rutas/cwd explícitos en subprocess.
- `tests/test_sprint3.py`: bootstrap CLI mockeado.
- Este informe, `docs/hotfix-test-isolation.md`.

Sin cambios en provider, modelos Pydantic, CitationValidator, embeddings, Chroma,
BM25, RRF, índices, corpus original, dependencias o modelo default.

## Estado de .env.example y siguiente commit

Se conserva intacto el cambio pendiente previo: cuatro variables de generación,
con modelo `gemini-3.8-flash`, temperatura `1.0`, máximo `4096` y timeout `60000`.
Son valores de ejemplo que coinciden con los defaults del código, sin secretos.
El ejemplo no es una fuente de configuración para los tests ni declara el modelo
efectivo de desarrollo. No corresponde cambiarlo a 3.5 para hacer pasar pruebas.

Recomiendo incluir esas cuatro líneas en un commit posterior junto con el hotfix
de tests y este informe: documentan configuración pública ya implementada pero
omitida del commit publicado. Incluir solo `.env.example`, nunca `.env`, corpus,
índices ni artefactos de la matriz. Título sugerido:
`test: isolate Gemini configuration and document environment defaults`.
No se crearon commits ni se hizo push.
