-- ============================================================
-- Vista: v_productos_clasificados
-- Capa de presentación para Análisis de Productos
-- ============================================================

CREATE OR REPLACE VIEW v_productos_clasificados AS
SELECT 
    vp.*,
    COALESCE(r.categoria, 'SIN CLASIFICAR') as categoria_producto,
    COALESCE(r.sub_categoria, 'Varios') as subcategoria_producto,
    t.modelo,
    t.supervisor
FROM ventas_producto vp
LEFT JOIN LATERAL (
    SELECT categoria, sub_categoria 
    FROM reglas_productos 
    WHERE vp.descripcion ILIKE '%' || keyword || '%' 
    ORDER BY prioridad ASC 
    LIMIT 1
) r ON true
LEFT JOIN tiendas t ON normalize_store_name(vp.sucursal) = normalize_store_name(t.nombre_datalive);

COMMENT ON VIEW v_productos_clasificados IS
'Vista para analizar ventas_producto clasificadas con reglas_productos.';
