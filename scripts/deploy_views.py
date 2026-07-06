"""Deploy a SQL view to PostgreSQL using the project's existing database connection."""

import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from database import get_pg_connection
from core.logger import get_logger
from psycopg2 import errors as pg_errors

log = get_logger("deploy_views")

VIEW_SQL_PATH = Path(__file__).resolve().parent.parent / "sql" / "views" / "v_auditoria_stock.sql"


def list_available_tables(conn):
    cur = conn.cursor()
    cur.execute("""
        SELECT table_name
        FROM information_schema.tables
        WHERE table_schema = 'public'
          AND table_type = 'BASE TABLE'
        ORDER BY table_name
    """)
    return [row[0] for row in cur.fetchall()]


def deploy():
    if not VIEW_SQL_PATH.exists():
        log.error("SQL file not found: %s", VIEW_SQL_PATH)
        sys.exit(1)

    sql = VIEW_SQL_PATH.read_text(encoding="utf-8")
    log.info("Reading %s (%d bytes)", VIEW_SQL_PATH.name, len(sql))

    conn = get_pg_connection()
    try:
        cur = conn.cursor()
        cur.execute(sql)
        conn.commit()
        log.info("View bi_auditoria_stock created/replaced successfully")
    except pg_errors.UndefinedTable as e:
        conn.rollback()
        log.error("UndefinedTable error: %s", e)
        log.error("This means a referenced table does not exist in the connected database.")
        try:
            tables = list_available_tables(conn)
            log.info("Available tables in public schema (%d):", len(tables))
            for t in tables:
                log.info("  - %s", t)
        except Exception as list_err:
            log.error("Could not list tables: %s", list_err)
        sys.exit(2)
    except Exception as e:
        conn.rollback()
        log.error("Deploy failed: %s", e)
        sys.exit(2)
    finally:
        conn.close()


if __name__ == "__main__":
    deploy()
