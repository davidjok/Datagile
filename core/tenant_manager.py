import json
from database import get_pg_connection

def get_tenant_config(slug: str) -> dict:
    """
    Carga la configuración de un tenant dado su slug.
    Retorna un diccionario con los datos del tenant o una configuración default
    si el tenant no existe o no está activo.
    """
    default_config = {"slug": "default", "db_schema": "public", "active": True, "config_json": {}}
    
    if not slug:
        return default_config

    conn = None
    try:
        # Usamos una conexión sin asignar un schema de tenant (tenant_slug=None)
        # para consultar la tabla master (que asumimos vive en el schema public)
        conn = get_pg_connection(tenant_slug=None)
        with conn.cursor() as cur:
            # Forzamos search_path a public para leer la tabla de configuración global
            cur.execute("SET search_path TO public;")
            cur.execute("""
                SELECT slug, db_schema, active, config_json 
                FROM tenants 
                WHERE slug = %s AND active = TRUE;
            """, (slug,))
            row = cur.fetchone()
            if row:
                return {
                    "slug": row[0],
                    "db_schema": row[1],
                    "active": row[2],
                    "config_json": row[3] if isinstance(row[3], dict) else json.loads(row[3] or "{}")
                }
    except Exception as e:
        import logging
        logging.getLogger(__name__).warning(f"Error cargando tenant '{slug}': {e}. Fallback a public.")
    finally:
        if conn:
            conn.close()
            
    return default_config
