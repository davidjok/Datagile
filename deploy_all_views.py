import sys
from pathlib import Path
from database import get_pg_connection

def deploy():
    conn = get_pg_connection()
    cur = conn.cursor()
    
    # 1. v_analisis_productos_categorias
    print("Desplegando v_analisis_productos_categorias...")
    cur.execute("""
    CREATE OR REPLACE VIEW v_analisis_productos_categorias AS
    WITH vtas_cat AS (
        SELECT 
            fecha::date AS fecha,
            sucursal,
            CASE 
                WHEN descripcion ILIKE '%bebida%' OR descripcion ILIKE '%gaseosa%' OR descripcion ILIKE '%coca%' THEN 'Bebidas'
                WHEN descripcion ILIKE '%empanada%' THEN 'Empanadas'
                WHEN descripcion ILIKE '%teque%' OR descripcion ILIKE '%tequeno%' THEN 'Tequeños'
                ELSE 'Otros'
            END AS categoria,
            SUM(monto) AS total_ventas
        FROM ventas_producto
        GROUP BY 1, 2, 3
    ),
    gastos_cat AS (
        SELECT 
            fecha::date AS fecha,
            sucursal,
            CASE 
                WHEN descripcion ILIKE '%bebida%' OR descripcion ILIKE '%gaseosa%' OR descripcion ILIKE '%coca%' THEN 'Bebidas'
                WHEN descripcion ILIKE '%empanada%' OR descripcion ILIKE '%tapa%' OR descripcion ILIKE '%carne%' THEN 'Empanadas'
                WHEN descripcion ILIKE '%teque%' OR descripcion ILIKE '%tequeno%' OR descripcion ILIKE '%masa%' THEN 'Tequeños'
                ELSE 'Otros'
            END AS categoria,
            SUM(monto) AS total_gastos
        FROM gastos
        GROUP BY 1, 2, 3
    )
    SELECT 
        COALESCE(v.fecha, g.fecha) AS fecha_base,
        COALESCE(v.sucursal, g.sucursal) AS sucursal,
        COALESCE(v.categoria, g.categoria) AS categoria,
        COALESCE(v.total_ventas, 0) AS total_ventas,
        COALESCE(g.total_gastos, 0) AS total_gastos
    FROM vtas_cat v
    FULL OUTER JOIN gastos_cat g 
        ON v.fecha = g.fecha 
        AND normalize_store_name(v.sucursal) = normalize_store_name(g.sucursal) 
        AND v.categoria = g.categoria;
    """)

    # 2. v_gastos_clasificados_v2
    print("Desplegando v_gastos_clasificados_v2...")
    cur.execute("""
    CREATE OR REPLACE VIEW v_gastos_clasificados_v2 AS
    SELECT 
        g.*,
        CASE 
            WHEN g.descripcion ILIKE ANY (ARRAY['%flete%', '%envio%', '%despacho%', '%uber%', '%cabify%', '%peaje%']) THEN 'Logística'
            WHEN g.descripcion ILIKE ANY (ARRAY['%lavandina%', '%detergente%', '%escoba%', '%bolsa%', '%trapo%', '%papel hig%', '%rollo%', '%servilleta%']) THEN 'Limpieza'
            WHEN g.descripcion ILIKE ANY (ARRAY['%resma%', '%lapicera%', '%cinta%', '%ticket%', '%tinta%', '%toner%']) THEN 'Papelería'
            WHEN g.descripcion ILIKE ANY (ARRAY['%luz%', '%agua%', '%gas%', '%internet%', '%wifi%', '%telefono%', '%abl%', '%rentas%']) THEN 'Servicios'
            WHEN g.descripcion ILIKE ANY (ARRAY['%plomero%', '%cerrajero%', '%electricista%', '%foco%', '%lampara%', '%pintura%', '%ferreteria%']) THEN 'Mantenimiento'
            WHEN g.descripcion ILIKE ANY (ARRAY['%extraccion%', '%retiro%', '%deposito%', '%banco%', '%prosegur%', '%cambio%']) THEN 'Movimiento Caja'
            ELSE COALESCE(g.tipo_gasto_auto, g.tipo_gasto, 'SIN CLASIFICAR')
        END AS categoria_dinamica
    FROM gastos g;
    """)

    # 3. v_alertas_semanales_accionables
    print("Desplegando v_alertas_semanales_accionables...")
    cur.execute("""
    CREATE OR REPLACE VIEW v_alertas_semanales_accionables AS
    WITH base AS (
        SELECT 
            a.sucursal AS tienda,
            sh.supervisor,
            a.severidad,
            a.tipo_anomalia,
            a.motivo AS detalle,
            a.fecha,
            ROW_NUMBER() OVER(
                PARTITION BY a.sucursal 
                ORDER BY 
                    CASE a.severidad WHEN 'CRITICAL' THEN 1 WHEN 'WARNING' THEN 2 ELSE 3 END ASC, 
                    a.fecha DESC
            ) as rn
        FROM v_anomalias_operativas a
        LEFT JOIN (
            SELECT nombre_datalive, supervisor 
            FROM dim_supervisores_hist 
            WHERE fecha_hasta IS NULL
        ) sh ON normalize_store_name(a.sucursal) = normalize_store_name(sh.nombre_datalive)
        JOIN tiendas t ON normalize_store_name(a.sucursal) = normalize_store_name(t.nombre_datalive)
        WHERE a.severidad IN ('CRITICAL', 'WARNING')
          AND t.modelo IN ('PROPIA', 'COFO')
    )
    SELECT 
        supervisor,
        tienda,
        CASE severidad WHEN 'CRITICAL' THEN 'Rojo' WHEN 'WARNING' THEN 'Amarillo' END AS gravedad,
        tipo_anomalia,
        detalle,
        ''::text AS estado_resolucion,
        ''::text AS derivado_a,
        ''::text AS notas_central
    FROM base
    WHERE rn <= 3
    ORDER BY 
        supervisor ASC NULLS LAST,
        CASE severidad WHEN 'CRITICAL' THEN 1 WHEN 'WARNING' THEN 2 END ASC,
        tienda ASC;
    """)

    conn.commit()
    conn.close()
    print("¡Todas las vistas deplegadas exitosamente!")

if __name__ == '__main__':
    deploy()
