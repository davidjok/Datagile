# Directorio de ingesta temporal para el cliente TDE
# ══════════════════════════════════════════════════════
# Aquí se almacenan:
#   - Archivos CSV/Excel crudos descargados desde Datalive antes de ingestarse
#   - Reportes temporales de gastos, decomisos, comandas
#   - Dumps intermedios de auditoría antes de materializar en PostgreSQL
#
# Política de retención:
#   - Los archivos en /raw/ se eliminan automáticamente tras 72h de la ingesta
#   - Los archivos en /archive/ se conservan 90 días para auditoría forense

Este directorio es ignorado por .gitignore (ver regla: clientes/*/data/)
