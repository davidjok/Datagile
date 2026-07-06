"""Generador de rotación de password para PostgreSQL (app_user).

Modo de uso recomendado (evita que la clave quede en el scrollback de la terminal):

    python scripts/rotate_db_pass.py > /tmp/rotacion.sql
    # 1. Ejecutar el ALTER USER dentro de psql:  \i /tmp/rotacion.sql  (o copiar/pegar)
    # 2. Actualizar DB_PASSWORD en los .env de cada consumidor (scraper, Metabase, scripts)
    # 3. Guardar la clave nueva en el gestor de contraseñas
    # 4. Borrar el archivo temporal:  rm -f /tmp/rotacion.sql

Este script NO se conecta a la base de datos ni ejecuta SQL — solo genera e imprime.
La password usa secrets.token_urlsafe(32): alfabeto [A-Za-z0-9_-], sin comillas ni
caracteres especiales de shell, por lo que es seguro embeberla entre comillas simples.
"""
import secrets

DB_USER = "app_user"


def main() -> None:
    new_pass = secrets.token_urlsafe(32)

    print("-- ============================================================")
    print(f"-- Rotación de password para el usuario PostgreSQL '{DB_USER}'")
    print("-- Ejecutar manualmente en psql (VPS: docker exec -it postgres_cluster")
    print("--   psql -U auditflow_admin -d postgres_datalive)")
    print("-- ============================================================")
    print(f"ALTER USER {DB_USER} WITH PASSWORD '{new_pass}';")
    print()
    print("-- Después de ejecutar el ALTER USER, actualizar en cada consumidor:")
    print(f"-- DB_PASSWORD={new_pass}")
    print("-- Consumidores conocidos: .env / .env.staging locales, env del contenedor")
    print("-- scraper_datalive, datasource 'Datalive' en Metabase (Admin > Databases).")
    print("-- Verificar conectividad y luego borrar este output del disco.")


if __name__ == "__main__":
    main()
