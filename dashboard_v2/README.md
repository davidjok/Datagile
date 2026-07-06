# Dashboard V2 (DataLive TDE)

Este paquete contiene la versión 2.0 (optimizada) de los dashboards gerenciales en Metabase.

## Arquitectura y Mejoras

- **Consolidación**: Se redujeron de 8 dashboards dispersos a 4 dashboards unificados con navegación por pestañas (Tabs).
- **Rendimiento**: Se implementaron vistas materializadas (`mv_tiendas_canonical`) y funciones SQL optimizadas (`normalize_store_name` IMMUTABLE) para reducir los tiempos de carga (LCP) que superaban los 6-8 segundos.
- **Mantenibilidad**: Los scripts de despliegue están unificados y comparten una configuración centralizada (`config.py`).

## Estructura de Archivos

- `sql/`: Scripts SQL para crear las vistas optimizadas en la "Gold Layer". **Deben ser ejecutados en Postgres antes de desplegar.**
- `dashboards/`: Scripts individuales para la creación de cada uno de los 4 dashboards principales.
- `config.py`: Configuraciones compartidas, cliente HTTP y layouts comunes.
- `deploy_v2.py`: Script principal para crear la colección "V2 — Draft", generar las cards y los dashboards, y establecer los enlaces (drill-downs).
- `rollback_v2.py`: Elimina las cards y dashboards, y archiva la colección V2.

## Cómo Desplegar

1. **Base de Datos**: Conéctese a la base de datos de Metabase (Postgres) y ejecute los 5 scripts ubicados en la carpeta `sql/` en orden. Esto creará las vistas, tablas y funciones necesarias.
2. **Dependencias**: Asegúrese de que existe el archivo `.env` en la raíz del proyecto (un nivel arriba de `dashboard_v2/`) con `METABASE_URL`, `METABASE_USER` y `METABASE_PASS`.
3. **Despliegue Metabase**:
   ```bash
   python deploy_v2.py
   ```
   Esto creará una colección nueva llamada "V2 — Draft" sin tocar los dashboards en producción actuales.

## Cómo Revertir

Si hay algún error durante el despliegue o desea limpiar la colección V2:
```bash
python rollback_v2.py
```
