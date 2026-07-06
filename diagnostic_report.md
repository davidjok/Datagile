| ID | Nombre Tarjeta | Tabla/Vista (FROM) | `fecha_filtro` (Field Filter) | Mapeo Dashboard (Fecha) | `sucursal` (Filter) | Mapeo (Sucursal) | Alias/Bug `sucursal` | Diagnóstico |
|---|---|---|---|---|---|---|---|---|
| 235 | VENTAS POR MODELO — MENSUAL | bi_kpis_diarios | Sí (ventas.fecha, date/month-year) | Sí | Sí | Sí | No | Mal Field (ventas vs bi_kpis_diarios) |
| 244 | NETO ESTIMADO POR MODELO Y MES | bi_kpis_diarios | Sí (ventas.fecha, date/month-year) | Sí | Sí | Sí | No | Mal Field (ventas vs bi_kpis_diarios) |
| 243 | TICKET PROMEDIO POR SUCURSAL Y MES | v_kpis_diarios | Sí (ventas.fecha, date/month-year) | Sí | Sí | Sí | No | Mal Field (ventas vs v_kpis_diarios) |
| 237 | VENTAS EFECTIVO VS ONLINE — POR SEMANA | v_kpis_diarios | Sí (ventas.fecha, date/month-year) | Sí | Sí | Sí | No | Mal Field (ventas vs v_kpis_diarios) |
| 238 | [N3] TOP 15 GASTOS DEL PERÍODO | v_gastos_niif | No declarada | No | Sí | Sí | No | OK (no filtra mes) |
| 247 | GASTOS POR MODELO - MENSUAL | bi_kpis_diarios | Sí (ventas.fecha, date/month-year) | Sí | Sí | Sí | No | Mal Field (ventas vs bi_kpis_diarios) |
| 239 | [N3] DETALLE FORENSE — TICKET A TICKET | v_gastos_niif | No declarada | No | Sí | Sí | No | OK (no filtra mes) |
| 239 | [N3] DETALLE FORENSE — TICKET A TICKET | v_gastos_niif | No declarada | No | Sí | Sí | No | OK (no filtra mes) |
| 239 | [N3] DETALLE FORENSE — TICKET A TICKET | v_gastos_niif | No declarada | No | Sí | Sí | No | OK (no filtra mes) |
| 240 | [NUEVO] SEMÁFORO CONSOLIDADO — RESUMEN EJECUTIVO | v_kpis_diarios | Sí (ventas.fecha, date/month-year) | Sí | Sí | Sí | No | Mal Field (ventas vs v_kpis_diarios) |
| 242 | Top Gastos por Categoria | bi_gastos_clasificados | Sí (gastos.fecha, date/month-year) | Sí | Sí | Sí | No | Mal Field (gastos vs bi_gastos_clasificados) |
| 245 | Agujero Negro | bi_gastos_clasificados | Sí (gastos.fecha, date/month-year) | Sí | Sí | Sí | Sí (usa alias/coalesce) | Mal Field (gastos vs bi_gastos_clasificados), Alias rompe inyección |
| 241 | Tendencia Crítica: ¿Las peores 5 sucursales están corrigiendo su gasto? | v_kpis_diarios | Sí (ventas.fecha, date/month-year) | Sí | Sí | Sí | Sí (usa alias/coalesce) | Mal Field (ventas vs v_kpis_diarios), Alias rompe inyección |
| 236 | Focos de Incendio: ¿Qué sucursales superan el 25% de ratio de gasto? | v_kpis_diarios | Sí (ventas.fecha, date/month-year) | Sí | Sí | Sí | Sí (usa alias/coalesce) | Mal Field (ventas vs v_kpis_diarios), Alias rompe inyección |
| 246 | Auditoría: Rendición de Cuentas por Sucursal | bi_gastos_clasificados | Sí (gastos.fecha, date/month-year) | Sí | Sí | Sí | No | Mal Field (gastos vs bi_gastos_clasificados) |
| 245 | Agujero Negro | bi_gastos_clasificados | Sí (gastos.fecha, date/month-year) | Sí | Sí | Sí | Sí (usa alias/coalesce) | Mal Field (gastos vs bi_gastos_clasificados), Alias rompe inyección |
| 246 | Auditoría: Rendición de Cuentas por Sucursal | bi_gastos_clasificados | Sí (gastos.fecha, date/month-year) | Sí | Sí | Sí | No | Mal Field (gastos vs bi_gastos_clasificados) |
| 248 | Desviación Mensual Gastos | bi_gastos_clasificados | No declarada | No | Sí | Sí | No | Regex no aplicó |
| 249 | Variación Ventas por Mes por Sucursal | bi_kpis_diarios | No declarada | No | Sí | Sí | No | Regex no aplicó |
| 250 | Variacion venta ultimas 3 semanas completas | bi_kpis_diarios | Sí (ventas.fecha, date/month-year) | Sí | Sí | Sí | No | Mal Field (ventas vs bi_kpis_diarios) |
| 251 | Monitor de Actualización | bi_kpis_diarios | No declarada | No | Sí | Sí | No | OK (no filtra mes) |
| 252 | Eficiencia de Stock: Ratio Despacho/Venta por Sucursal | cliente_tde.pedidos_fabrica_detalle | Sí (ventas.fecha, date/month-year) | Sí | Sí | Sí | Sí (usa alias/coalesce) | Mal Field (ventas vs cliente_tde.pedidos_fabrica_detalle), Alias rompe inyección |
| 254 | Dispersión de Fraude (Fugas vs Decomisos) | ventas_producto | Sí (ventas.fecha, date/month-year) | Sí | Sí | Sí | No | Mal Field (ventas vs ventas_producto) |
| 256 | Matriz Maestra Forense de Stock | param_fechas | No declarada | No | Sí | Sí | No | OK (no filtra mes) |
| 255 | Evolución de Ajustes Manuales | ventas_producto | Sí (ventas.fecha, date/month-year) | Sí | Sí | Sí | No | Mal Field (ventas vs ventas_producto) |
| 257 | Alerta de Mercadería Paralela (Venden > Reciben) | cliente_tde.pedidos_fabrica_detalle | No declarada | No | Sí | Sí | Sí (usa alias/coalesce) | OK (no filtra mes), Alias rompe inyección |
| 258 | Alerta de Fuga o Caja Negra (Reciben > Venden) | cliente_tde.pedidos_fabrica_detalle | No declarada | No | Sí | Sí | Sí (usa alias/coalesce) | OK (no filtra mes), Alias rompe inyección |
| 266 | Registro de Gastos Duplicados | v_auditoria_gastos_duplicados | Sí (bi_gastos_clasificados.fecha, date/month-year) | Sí | No | No | No | Mal Field (bi_gastos_clasificados vs v_auditoria_gastos_duplicados) |
| 296 | Comparativo Categoria | bi_gastos_clasificados | No declarada | No | Sí | Sí | No | Regex no aplicó |
| 239 | [N3] DETALLE FORENSE — TICKET A TICKET | v_gastos_niif | No declarada | No | Sí | Sí | No | OK (no filtra mes) |
