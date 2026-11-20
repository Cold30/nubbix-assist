# nubbix-assist

Proyecto Integrador M2 de AI Engineering de SoyHenry: base para un asistente de consulta de documentación interna con RAG (recuperación de información para generar respuestas fundamentadas).

## Estado inicial

Solo se prepara la estructura del proyecto Python. Todavía no hay ingesta, búsqueda, embeddings, índice, generación de respuestas ni dependencias de ejecución. Los proveedores y métodos se elegirán y justificarán más adelante.

```text
data/corpus/         Documentos fuente locales y guía de incorporación
docs/decisions.md   Decisiones y justificaciones
src/nubbix_assist/  Paquete Python inicial
tests/             Espacio para futuras pruebas
pyproject.toml     Metadatos del proyecto
```

El corpus previsto incluye `hr_policies.md`, `it_manual.md` y `finance_processes.md`. Aún no se incorporaron documentos ni se inventó su contenido. Consultar [la guía del corpus](data/corpus/README.md) antes de agregarlos.

## Uso local

Requiere Python 3.11 o superior. Desde la raíz, crear un entorno con `python -m venv .venv`. No hay comandos de aplicación ni pruebas implementadas todavía. No se incluye `.env.example` porque aún no se definieron variables de configuración ni proveedor.

## Relación con M1

Repositorio independiente de [nubbix-ai-triage](https://github.com/Cold30/nubbix-ai-triage), correspondiente a M1. Tiene historial propio, sin fork ni submódulos. No se copió código ni material de M1; cualquier reutilización futura se evaluará por separado.
