Audita la integridad de datalive.db sin modificar nada:
1. Lista todas las tablas y sus conteos de filas
2. Verifica que v_ventas_tiendas devuelve resultados (JOIN funcionando)
3. Busca sucursales en `ventas` que no están en `tiendas` (IDs AUTO-XXXX sin mapear)
4. Detecta fechas con gaps mayores a 3 días por sucursal
5. Revisa archivos_procesados vs archivos reales en ./descargas/
Escribe el resultado en scratch/db_health.md. No modifiques nada.
