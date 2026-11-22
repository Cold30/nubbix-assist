# Decisiones del proyecto

## Inicialización

- **Repositorio independiente:** separar M2 de M1 permite conservar su historial y tomar decisiones propias sin modificar el clasificador de tickets.
- **Corpus en Markdown local:** los tres documentos previstos tendrán una ubicación estable en `data/corpus/`, fácil de revisar manualmente. Su contenido y sus permisos aún están pendientes; se excluyen de Git por defecto.
- **Estructura `src/`:** reservar un paquete Python separado de los datos, la documentación y las futuras pruebas.
- **Configuración pendiente:** no elegir todavía proveedor, dependencias de RAG ni variables de entorno; se incorporarán cuando exista una necesidad concreta.

## Decisiones registradas

- [ADR-001: modelos trazables y dos estrategias de chunking](ADR-001-chunking.md),
  provisional (2026-11-21). Se inspeccionaron los tres documentos locales, que
  permanecen ignorados por Git. Fixed-size 80 palabras/16 overlap produce 21
  chunks; structure-aware conserva 18 secciones completas. Pendiente medir
  retrieval antes de elegir una estrategia definitiva.

- **Auditoría Sprint 1 (2026-11-22):** contratos validados y parser ATX corregido,
  con 26 tests aprobados y conteos 21/18 confirmados. Ambas estrategias pasan a
  v2 por cambios en el análisis compartido de secciones: regenerar IDs de chunks
  anteriores. Continúa el baseline por palabras hasta elegir modelo/tokenizer;
  no se agregan SDKs. Ver contrato de evidencia, representación futura para
  embeddings y alternativas de conteo en el ADR.

- [ADR-002: embeddings Google y Chroma persistente](ADR-002-embeddings-vector-store.md),
  2026-11-22: `gemini-embedding-001`, 768 dimensiones, tareas retrieval separadas,
  normalización L2 v1, enriquecimiento source/domain/context v1 y manifiestos por
  colección de estrategia v2. SDK y Chroma fijados; sin LangChain. Validación real
  pendiente de autorización; conteo de tokens del modelo no disponible de forma
  universal, con presupuesto local de bytes documentado y modo remoto estricto.

## Próximas decisiones

Registrar fusión híbrida, generación y evaluación cuando se aborden. No están
implementadas. Revisar límites reales, permisos de envío del corpus, representación
y parámetros antes de fijar el golden dataset. No elegir chunker sin evals.
