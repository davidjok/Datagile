import psycopg2
import sys

# Parámetros de conexión al entorno de staging (interno del docker)
DB_HOST = "postgres-cluster"
DB_PORT = 5432
DB_NAME = "postgres_datalive"
DB_USER_APP = "app_user"
DB_PASS_APP = "SecureAppUser2026!"
DB_USER_ADMIN = "auditflow_admin"
DB_PASS_ADMIN = "CAMBIAR_POR_PASSWORD_SEGURO_MIN_32_CHARS_2026!"

def get_connection(as_admin=False):
    return psycopg2.connect(
        host=DB_HOST,
        port=DB_PORT,
        dbname=DB_NAME,
        user=DB_USER_ADMIN if as_admin else DB_USER_APP,
        password=DB_PASS_ADMIN if as_admin else DB_PASS_APP
    )

def setup_tenants():
    print("Iniciando setup de tenants para la prueba...")
    conn = get_connection(as_admin=True)
    try:
        with conn.cursor() as cur:
            cur.execute("SET search_path TO public;")
            cur.execute("""
                CREATE TABLE IF NOT EXISTS tenants (
                    id SERIAL PRIMARY KEY,
                    slug VARCHAR(255) UNIQUE NOT NULL,
                    db_schema VARCHAR(255) NOT NULL,
                    active BOOLEAN DEFAULT TRUE,
                    config_json JSONB
                );
            """)
            for tenant in ['tenant_a', 'tenant_b']:
                schema_name = f"tenant_{tenant}"
                cur.execute("""
                    INSERT INTO tenants (slug, db_schema, active, config_json)
                    VALUES (%s, %s, TRUE, '{}')
                    ON CONFLICT (slug) DO NOTHING;
                """, (tenant, schema_name))
                
                cur.execute(f"CREATE SCHEMA IF NOT EXISTS {schema_name};")
                # Ensure app_user can access the schema
                cur.execute(f"GRANT USAGE ON SCHEMA {schema_name} TO app_user;")
        conn.commit()
    finally:
        conn.close()

def setup_ventas_table():
    conn = get_connection(as_admin=True)
    try:
        with conn.cursor() as cur:
            cur.execute("SET search_path TO public;")
            cur.execute("""
                CREATE TABLE IF NOT EXISTS ventas (
                    id SERIAL PRIMARY KEY,
                    fecha DATE NOT NULL,
                    sucursal VARCHAR(255),
                    monto DECIMAL,
                    tenant_id VARCHAR(50) DEFAULT current_setting('app.current_tenant_id', true)
                );
                ALTER TABLE ventas ENABLE ROW LEVEL SECURITY;
                ALTER TABLE ventas FORCE ROW LEVEL SECURITY;
                DROP POLICY IF EXISTS tenant_isolation_ventas ON ventas;
                CREATE POLICY tenant_isolation_ventas ON ventas
                    FOR ALL
                    USING (tenant_id = current_setting('app.current_tenant_id', true));
                
                -- Give app_user access to the table
                GRANT ALL PRIVILEGES ON TABLE ventas TO app_user;
                GRANT ALL PRIVILEGES ON ALL SEQUENCES IN SCHEMA public TO app_user;
            """)
            cur.execute("DELETE FROM ventas WHERE tenant_id IN ('tenant_a', 'tenant_b');")
        conn.commit()
    finally:
        conn.close()

def run_test():
    setup_ventas_table()
    
    # Run tests as app_user
    conn = get_connection(as_admin=False)
    try:
        with conn.cursor() as cur:
            cur.execute("SET search_path TO public;")

            # Inyectar Control Data
            print("Insertando datos de control...")
            cur.execute("SET app.current_tenant_id = 'tenant_a';")
            cur.execute("INSERT INTO ventas (fecha, sucursal, monto) VALUES (CURRENT_DATE, 'Sucursal A', 100);")
            
            cur.execute("SET app.current_tenant_id = 'tenant_b';")
            cur.execute("INSERT INTO ventas (fecha, sucursal, monto) VALUES (CURRENT_DATE, 'Sucursal B', 200);")
            conn.commit()

            print("\\n=== Ejecutando script de Validación ===")
            
            # Conexión 1
            cur.execute("SET app.current_tenant_id = 'tenant_a';")
            cur.execute("SELECT count(*) FROM ventas;")
            count_a = cur.fetchone()[0]
            print(f"Count para tenant_a: {count_a}")

            # Conexión 2
            cur.execute("SET app.current_tenant_id = 'tenant_b';")
            cur.execute("SELECT count(*) FROM ventas;")
            count_b = cur.fetchone()[0]
            print(f"Count para tenant_b: {count_b}")

            # Validación de fallo por omisión (Resetear el contexto)
            cur.execute("RESET app.current_tenant_id;")
            # Alternativamente, definir como una cadena vacía o default:
            cur.execute("SET app.current_tenant_id = '';")
            cur.execute("SELECT count(*) FROM ventas WHERE tenant_id IN ('tenant_a', 'tenant_b');")
            count_omission = cur.fetchone()[0]
            print(f"Count sin tenant_id: {count_omission}")

            # Evaluación
            success = True
            if count_a != 1:
                print(f"❌ FALLO RLS: tenant_a ve {count_a} registros, se esperaba 1.")
                success = False
            if count_b != 1:
                print(f"❌ FALLO RLS: tenant_b ve {count_b} registros, se esperaba 1.")
                success = False
            if count_omission != 0:
                print(f"❌ FALLO RLS: Omisión ve {count_omission} registros, se esperaba 0.")
                success = False
            
            if success:
                print("✅ TEST PASADO: El aislamiento RLS es total.")
            else:
                print("⚠️ DIAGNÓSTICO: La política RLS está fallando en el aislamiento.")
                sys.exit(1)
                
    finally:
        conn.close()

if __name__ == "__main__":
    setup_tenants()
    run_test()
