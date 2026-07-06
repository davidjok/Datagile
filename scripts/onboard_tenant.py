import argparse
import os
import sys
import json
import requests
import psycopg2

# Asegurar que importemos database.py desde la raíz
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))
from database import get_pg_connection

# Variables de entorno para Metabase (usadas en la creación de usuarios y colecciones vía API)
MB_URL = os.environ.get("MB_URL", "http://localhost:3000")
MB_ADMIN_EMAIL = os.environ.get("MB_ADMIN_EMAIL", "admin@metabase.local")
MB_ADMIN_PASSWORD = os.environ.get("MB_ADMIN_PASSWORD", "admin123")

def run_migrations_for_tenant(conn, schema: str):
    """Ejecuta un script base para poblar las tablas si usamos aislamiento estricto por schema."""
    with conn.cursor() as cur:
        # 1. Crear el Schema propio del tenant
        cur.execute(f"CREATE SCHEMA IF NOT EXISTS {schema};")
        cur.execute(f"SET search_path TO {schema}, public;")
        
        # 2. Replicar estructuras de tablas. En un escenario real esto invocaría
        # tu suite de herramientas de migración (ej: alembic o ejecución de archivos SQL).
        cur.execute("""
            CREATE TABLE IF NOT EXISTS ventas (
                id SERIAL PRIMARY KEY,
                fecha DATE NOT NULL,
                sucursal VARCHAR(255),
                monto DECIMAL,
                tenant_id VARCHAR(50) DEFAULT current_setting('app.current_tenant_id', true)
            );
            
            -- Habilitamos RLS incluso a nivel schema como defensa en profundidad
            ALTER TABLE ventas ENABLE ROW LEVEL SECURITY;
            DROP POLICY IF EXISTS tenant_isolation_ventas ON ventas;
            CREATE POLICY tenant_isolation_ventas ON ventas
                FOR ALL
                USING (tenant_id = current_setting('app.current_tenant_id', true));
        """)
        
        # 3. Otorgar privilegios a app_user para que el scraper diario pueda insertar/leer datos
        cur.execute(f"""
            GRANT USAGE ON SCHEMA {schema} TO app_user;
            GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA {schema} TO app_user;
            GRANT USAGE, SELECT, UPDATE ON ALL SEQUENCES IN SCHEMA {schema} TO app_user;
            ALTER DEFAULT PRIVILEGES IN SCHEMA {schema} GRANT SELECT, INSERT, UPDATE, DELETE ON TABLES TO app_user;
            ALTER DEFAULT PRIVILEGES IN SCHEMA {schema} GRANT USAGE, SELECT, UPDATE ON SEQUENCES TO app_user;
        """)
        conn.commit()

def onboard_metabase_user(slug: str):
    """Crea un usuario en Metabase y asigna una colección filtrada (Best-effort por API)."""
    print(f"\n🔄 Conectando a Metabase API en {MB_URL}...")
    try:
        # 1. Obtener Token de Administrador
        session_res = requests.post(f"{MB_URL}/api/session", json={
            "username": MB_ADMIN_EMAIL,
            "password": MB_ADMIN_PASSWORD
        }, timeout=5)
        
        if session_res.status_code == 200:
            token = session_res.json().get("id")
            headers = {"X-Metabase-Session": token, "Content-Type": "application/json"}
            
            # 2. Crear Colección de Datos para el Tenant
            print(f"📦 Creando colección para '{slug}'...")
            coll_res = requests.post(f"{MB_URL}/api/collection", headers=headers, json={
                "name": f"Tenant - {slug}",
                "color": "#509EE3",
                "description": f"Colección exclusiva asignada al tenant {slug}"
            }, timeout=5)
            
            # 3. Crear Usuario (Cuenta Cliente)
            email_tenant = f"admin@{slug.replace('_', '-')}.agilearning.net"
            print(f"👤 Creando usuario '{email_tenant}' en Metabase...")
            
            # Nota: Asumiendo que Group 1 es All Users / grupo base
            # En producción, se usaría un group_id exclusivo creado previamente para sandboxing
            user_res = requests.post(f"{MB_URL}/api/user", headers=headers, json={
                "first_name": slug.capitalize(),
                "last_name": "Tenant",
                "email": email_tenant,
                "password": f"TempPass{slug.capitalize()}2026!",
                "group_ids": [1] 
            }, timeout=5)
            
            if user_res.status_code in [200, 201]:
                print(f"✅ Onboarding de Metabase exitoso.")
            else:
                print(f"⚠️ El usuario no se pudo crear en MB (Código: {user_res.status_code}). Puede que ya exista.")
        else:
            print(f"⚠️ Error al autenticar en Metabase (Status: {session_res.status_code}). Omitiendo integración.")
    except Exception as e:
        print(f"⚠️ Advertencia: No se alcanzó la API de Metabase ({e}). Asegúrate de configurar MB_URL.")

def onboard_tenant(slug: str):
    schema_name = f"tenant_{slug}"
    print("=================================================")
    print(f"🚀 INICIANDO ONBOARDING PARA: {slug}")
    print(f"📂 Schema Objetivo: {schema_name}")
    print("=================================================")

    # Pedimos la conexión global (sin tenant context) para escribir en el esquema 'public'
    conn = get_pg_connection(tenant_slug=None)
    try:
        with conn.cursor() as cur:
            # 1. Inserción en tabla maestra 'tenants' (Schema public)
            cur.execute("SET search_path TO public;")
            cur.execute("""
                INSERT INTO tenants (slug, db_schema, active, config_json)
                VALUES (%s, %s, TRUE, %s)
                ON CONFLICT (slug) DO NOTHING
                RETURNING id;
            """, (slug, schema_name, json.dumps({"metabase_email": f"admin@{slug.replace('_', '-')}.agilearning.net"})))
            
            res = cur.fetchone()
            if not res:
                print(f"⚠️ El tenant '{slug}' ya se encontraba registrado en la base de datos.")
            else:
                print(f"✅ Registro creado exitosamente en tabla maestra (Tenant ID: {res[0]})")
        
        # 2. Setup del entorno en la BD (Schema isolation + DDLs)
        print("🛠️ Ejecutando inicialización y migraciones en PostgreSQL...")
        run_migrations_for_tenant(conn, schema_name)
        print("✅ Base de datos para el tenant completamente lista.")

    except Exception as e:
        print(f"❌ Error crítico gestionando la base de datos: {e}")
        conn.rollback()
        sys.exit(1)
    finally:
        conn.close()

    # 3. Provisionamiento de BI Dashboard
    onboard_metabase_user(slug)
    
    print("\n🎉 ONBOARDING FINALIZADO EXITOSAMENTE 🎉")
    print(f"El inquilino '{slug}' está provisionado y listo para operar.\n")

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Automatización de Onboarding para un nuevo Tenant en SaaS.")
    parser.add_argument("--slug", required=True, help="Slug único e identificador corto del cliente (ej: tde, dev_client).")
    args = parser.parse_args()
    
    onboard_tenant(args.slug)
