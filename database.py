import psycopg2
from psycopg2 import extras, pool
import atexit
from config import settings

# Configuración PostgreSQL (para compatibilidad de importación)
PG_HOST = settings.db_host
PG_PORT = str(settings.db_port)
PG_USER = settings.db_user
PG_PASS = settings.db_pass
PG_DB = settings.db_name

class PooledConnectionWrapper:
    """Wrapper alrededor de una conexión psycopg2 para devolverla al pool al cerrarse."""
    def __init__(self, pool_inst, conn):
        self._pool = pool_inst
        self._conn = conn
        self._closed = False

    def __getattr__(self, name):
        return getattr(self._conn, name)

    def close(self):
        if not self._closed:
            try:
                self._pool.putconn(self._conn)
            except Exception as e:
                print(f"⚠️ Error al devolver la conexión al pool: {e}")
            self._closed = True

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        if exc_type is not None:
            try:
                self._conn.rollback()
            except Exception:
                pass
        self.close()

_pool = None

def get_connection_pool():
    global _pool
    if _pool is None:
        try:
            _pool = pool.ThreadedConnectionPool(
                minconn=1,
                maxconn=20,
                host=PG_HOST,
                port=int(PG_PORT),
                database=PG_DB,
                user=PG_USER,
                password=PG_PASS
            )
        except Exception as e:
            print(f"❌ ERROR CRÍTICO: No se pudo crear el pool de conexiones a la base de datos: {e}")
            raise e
    return _pool

@atexit.register
def close_connection_pool():
    global _pool
    if _pool is not None:
        try:
            _pool.closeall()
            print("🔌 Pool de conexiones de base de datos cerrado con éxito.")
        except Exception as e:
            print(f"⚠️ Error al cerrar el pool de conexiones: {e}")

def get_pg_connection(tenant_slug=None):
    """Retorna una conexión a PostgreSQL del pool o lanza una excepción."""
    p = get_connection_pool()
    max_retries = 3
    for attempt in range(max_retries):
        conn = p.getconn()
        if conn.closed == 0:
            try:
                # Validar la conexión antes de entregarla
                with conn.cursor() as cursor:
                    cursor.execute("SELECT 1;")
                
                # Configurar el search path del esquema dinámicamente
                db_schema = "public"
                
                import os
                if not tenant_slug:
                    tenant_slug = os.environ.get("TENANT_SLUG", None)

                if tenant_slug:
                    try:
                        with conn.cursor() as cur:
                            cur.execute("SELECT db_schema FROM tenants WHERE slug = %s AND active = TRUE;", (tenant_slug,))
                            row = cur.fetchone()
                            if row:
                                db_schema = row[0]
                    except Exception:
                        conn.rollback()
                
                if db_schema and db_schema != "public":
                    with conn.cursor() as cur:
                        try:
                            cur.execute(f"CREATE SCHEMA IF NOT EXISTS {db_schema};")
                        except Exception:
                            conn.rollback()
                        cur.execute(f"SET search_path TO {db_schema}, public;")
                        # Aplicar contexto para RLS
                        cur.execute("SET app.current_tenant_id = %s;", (tenant_slug,))
                    conn.commit()
                else:
                    with conn.cursor() as cur:
                        cur.execute("SET search_path TO public;")
                        # Aplicar contexto para RLS incluso en public
                        cur.execute("SET app.current_tenant_id = %s;", (tenant_slug or 'default',))
                    conn.commit()

                return PooledConnectionWrapper(p, conn)
            except Exception:
                p.putconn(conn, close=True)
        else:
            p.putconn(conn, close=True)
            
    raise psycopg2.OperationalError("❌ ERROR: No se pudo obtener una conexión activa del pool de base de datos.")

def ejecutar_lote_pg(query_pg, lista_datos, conn=None, tenant_slug=None):
    """Escribe un lote de datos directamente en PostgreSQL."""
    if not lista_datos:
        return
    
    conn_provided = conn is not None
    conn_pg = conn if conn_provided else get_pg_connection(tenant_slug=tenant_slug)
    try:
        cursor_pg = conn_pg.cursor()
        extras.execute_batch(cursor_pg, query_pg, lista_datos)
        conn_pg.commit()
        print(f"✅ Guardados {len(lista_datos)} registros en PostgreSQL")
    except Exception as e:
        print(f"❌ ERROR CRÍTICO EN POSTGRESQL: {e}")
        try:
            conn_pg.rollback()
        except Exception:
            pass
        raise
    finally:
        if not conn_provided:
            conn_pg.close()

def ejecutar_doble_escritura_lote(query_sqlite, query_pg, lista_datos):
    """DEPRECATED: Usar ejecutar_lote_pg directamente."""
    ejecutar_lote_pg(query_pg, lista_datos)

def ejecutar_doble_escritura(query_sqlite, query_pg, params):
    """DEPRECATED: Usar execute_query directamente."""
    execute_query(query_pg, params)

def execute_query(query, params=None, fetch=False, tenant_slug=None):
    """Helper genérico para consultas en Postgres"""
    conn = get_pg_connection(tenant_slug=tenant_slug)
    try:
        cursor = conn.cursor()
        if params:
            cursor.execute(query, params)
        else:
            cursor.execute(query)
        
        if fetch:
            return cursor.fetchall()
        else:
            conn.commit()
    except Exception as e:
        try:
            conn.rollback()
        except Exception:
            pass
        raise e
    finally:
        conn.close()

