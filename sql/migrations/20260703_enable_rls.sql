-- sql/migrations/20260703_enable_rls.sql
-- 1. Asegurar que exista la columna tenant_id en las tablas clave
ALTER TABLE ventas ADD COLUMN IF NOT EXISTS tenant_id VARCHAR(50) DEFAULT 'default';
ALTER TABLE gastos ADD COLUMN IF NOT EXISTS tenant_id VARCHAR(50) DEFAULT 'default';
ALTER TABLE modificaciones_stock ADD COLUMN IF NOT EXISTS tenant_id VARCHAR(50) DEFAULT 'default';

-- 2. Habilitar RLS explícitamente a nivel tabla
ALTER TABLE ventas ENABLE ROW LEVEL SECURITY;
ALTER TABLE gastos ENABLE ROW LEVEL SECURITY;
ALTER TABLE modificaciones_stock ENABLE ROW LEVEL SECURITY;

-- 3. Limpiar políticas previas si existiesen
DROP POLICY IF EXISTS tenant_isolation_ventas ON ventas;
DROP POLICY IF EXISTS tenant_isolation_gastos ON gastos;
DROP POLICY IF EXISTS tenant_isolation_stock ON modificaciones_stock;

-- 4. Crear las Políticas
-- La política evalúa TRUE si la columna tenant_id coincide con el setting actual de la sesión.
-- El flag "true" en current_setting evita errores si la variable no está seteada (retorna null).
CREATE POLICY tenant_isolation_ventas ON ventas
    FOR ALL
    USING (tenant_id = current_setting('app.current_tenant_id', true));

CREATE POLICY tenant_isolation_gastos ON gastos
    FOR ALL
    USING (tenant_id = current_setting('app.current_tenant_id', true));

CREATE POLICY tenant_isolation_stock ON modificaciones_stock
    FOR ALL
    USING (tenant_id = current_setting('app.current_tenant_id', true));

-- IMPORTANTE: Para que RLS se aplique, el usuario de la DB NO DEBE ser superuser 
-- ni tener el rol BYPASSRLS. Si se conecta con el dueño (owner) de la tabla, 
-- se debe ejecutar ALTER TABLE <tabla> FORCE ROW LEVEL SECURITY; o conectar
-- usando un usuario con permisos DML limitados.
