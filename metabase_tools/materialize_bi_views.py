
import logging
import subprocess

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
log = logging.getLogger("materialize_bi")

VIEWS = ["v_kpis_diarios", "v_ventas_enriquecidas", "v_gastos_clasificados", "v_anomalias_operativas", "v_store_scoring"]

def run_pg_cmd(sql: str):
    cmd = ["docker", "exec", "-i", "postgres_datalive", "psql", "-U", "postgres", "-d", "datalive", "-c", sql]
    subprocess.run(cmd, check=True)

def main():
    log.info("Iniciando materializacion de vistas BI para performance...")
    
    for view in VIEWS:
        table = view.replace("v_", "bi_")
        log.info(f"Creando snapshot: {table} desde {view}...")
        
        # Drop existing
        run_pg_cmd(f"DROP TABLE IF EXISTS {table} CASCADE;")
        
        # Create as table (snapshot)
        run_pg_cmd(f"CREATE TABLE {table} AS SELECT * FROM {view};")
        
        # Add indices based on common filters
        log.info(f"  A\u00f1adiendo indices a {table}...")
        try:
            run_pg_cmd(f"CREATE INDEX idx_{table}_fecha ON {table}(fecha);")
            run_pg_cmd(f"CREATE INDEX idx_{table}_sucursal ON {table}(sucursal);")
            if "scoring" not in table:
                run_pg_cmd(f"CREATE INDEX idx_{table}_supervisor ON {table}(supervisor);")
                run_pg_cmd(f"CREATE INDEX idx_{table}_modelo ON {table}(modelo);")
        except Exception as e:
            log.warning(f"  Aviso: Algunos indices no pudieron crearse en {table}: {e}")

    log.info("Materializacion completada. Ahora Metabase debe apuntar a las tablas 'bi_' para maxima velocidad.")

if __name__ == "__main__":
    main()
