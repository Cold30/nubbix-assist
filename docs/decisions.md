# Decisiones del proyecto

## Inicialización

- **Repositorio independiente:** separar M2 de M1 permite conservar su historial y tomar decisiones propias sin modificar el clasificador de tickets.
- **Corpus en Markdown local:** los tres documentos previstos tendrán una ubicación estable en `data/corpus/`, fácil de revisar manualmente. Su contenido y sus permisos aún están pendientes; se excluyen de Git por defecto.
- **Estructura `src/`:** reservar un paquete Python separado de los datos, la documentación y las futuras pruebas.
- **Configuración pendiente:** no elegir todavía proveedor, dependencias de RAG ni variables de entorno; se incorporarán cuando exista una necesidad concreta.

## Próximas decisiones

Registrar aquí la elección y el motivo de cada método: segmentación, embeddings, almacenamiento, recuperación, generación y evaluación. Para cada decisión, anotar fecha, alternativas consideradas, evidencia y limitaciones. Ninguno de estos métodos está seleccionado o implementado todavía.
