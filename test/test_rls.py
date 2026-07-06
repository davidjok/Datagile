import os
from database import execute_query, get_pg_connection

def setup_test_data():
    """Prepara datos falsos en la base de datos para la prueba."""
    conn = get_pg_connection(tenant_slug="public")
    try:
        with conn.cursor() as cur:
            # Crear una tabla simplificada si no existe y habilitar RLS para la prueba
            cur.execute("""
                CREATE TABLE IF NOT EXISTS test_ventas (
                    id SERIAL PRIMARY KEY,
                    tenant_id VARCHAR(50),
                    monto DECIMAL
                );
                ALTER TABLE test_ventas ENABLE ROW LEVEL SECURITY;
                DROP POLICY IF EXISTS tenant_isolation_test ON test_ventas;
                CREATE POLICY tenant_isolation_test ON test_ventas
                    FOR ALL
                    USING (tenant_id = current_setting('app.current_tenant_id', true));
                
                -- Limpiar e insertar datos mock para dos tenants
                DELETE FROM test_ventas;
                INSERT INTO test_ventas (tenant_id, monto) VALUES ('tenant_A', 1500);
                INSERT INTO test_ventas (tenant_id, monto) VALUES ('tenant_B', 3000);
            """)
        conn.commit()
    finally:
        conn.close()

def test_rls():
    setup_test_data()
    
    # Prueba 1: Tenant A consulta la tabla. Solo debe ver su fila.
    print("Simulando sesión para tenant_A...")
    res_a = execute_query("SELECT monto FROM test_ventas;", fetch=True, tenant_slug="tenant_A")
    assert len(res_a) == 1, f"Tenant A debería ver 1 fila, vio {len(res_a)}"
    assert float(res_a[0][0]) == 1500, "El monto de A es incorrecto"
    print("✅ Éxito: tenant_A solo ve sus propios datos.")
    
    # Prueba 2: Tenant B intenta consultar explícitamente la data de A
    print("Simulando sesión para tenant_B, intentando robar datos de A...")
    res_cross = execute_query("SELECT * FROM test_ventas WHERE tenant_id = 'tenant_A';", fetch=True, tenant_slug="tenant_B")
    
    # RLS debe intervenir y ocultar esa fila, devolviendo 0 resultados
    assert len(res_cross) == 0, f"⚠️ FALLO DE AISLAMIENTO: tenant_B vio {len(res_cross)} filas de A!"
    print("✅ Aislamiento exitoso: tenant_B recibió 0 filas al intentar consultar datos del tenant_A.")

    print("\n🚀 Todos los tests RLS pasaron correctamente.")

if __name__ == "__main__":
    test_rls()
