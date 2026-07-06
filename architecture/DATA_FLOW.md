# DATA_FLOW.md — Flujo de Datos Completo

> Trazabilidad end-to-end: desde el portal web hasta Metabase.

---

## 1. Flujo Principal (ejecución diaria)

```
06:00 Madrid
    │
    ▼ scheduler.py (Docker)
    │
    ▼ python src/main.py
    │
    ├──► AuthAgent.login()
    │        │ Playwright → portal Datalive
    │        │ Credenciales de .env
    │        └── Sesión activa (cookies Playwright)
    │
    ├──► ReportAgent.run()
    │        │ Estrategia 1: AJAX directo
    │        │   POST RP/ventas_datos.php {id_empresa: 189, fecha: ...}
    │        │   → ./descargas/DDMMYYYY_Ventas_por_periodo.xlsx
    │        │   POST RP/comandas_datos.php
    │        │   → ./descargas/DDMMYYYY_Reporte_de_comandas.xlsx
    │        │ Estrategia 2 (fallback): browser + network intercept
    │        └── Archivos Excel en ./descargas/
    │
    ├──► ComprobantesAgent.run()
    │        │ Por cada sucursal activa (48)
    │        │ Navegación browser + descarga
    │        └── ./descargas/comprobantes/DDMMYYYY_SUCURSAL.xlsx
    │
    └──► AntiFraudeAgent.run()
             │ 6 tipos de reporte × N sucursales
             │ Archivos .xls (HTML disfrazado)
             └── ./descargas/anti_fraude/DDMMYYYY_*.xls
                                │
                                ▼
                    consolidador.py
                                │
                    ┌───────────┴───────────────────────────────┐
                    │ Para cada archivo nuevo (no en            │
                    │ archivos_procesados):                     │
                    │                                           │
                    │ 1. Detectar tipo por nombre de archivo    │
                    │ 2. Leer:                                  │
                    │    .xlsx → openpyxl                       │
                    │    .xls (anti_fraude) → pd.read_html      │
                    │ 3. Limpiar y normalizar:                  │
                    │    - nombres de sucursales                │
                    │    - fechas → DDMMYYYY                    │
                    │    - tipos de datos                       │
                    │ 4. Deduplicar por hash                    │
                    │ 5. database.py → dual-write               │
                    │ 6. Registrar en archivos_procesados       │
                    └───────────────────────────────────────────┘
                                │
                    ┌───────────┴─────────────┐
                    ▼                         ▼
            SQLite datalive.db         PostgreSQL datalive
            (backup / legacy)          (producción)
            fechas TEXT DDMMYYYY       ventas.fecha: DATE
                                       gastos.fecha: DATE
                                       decomisos.fecha: TEXT (*)
                                              │
                                    ┌─────────┘
                                    │ clasificador.py (opcional)
                                    │ UPDATE gastos SET tipo_gasto_auto = ...
                                    │ WHERE tipo_gasto_auto IS NULL
                                    │
                                    ▼
                              Capa semántica
                              (vistas SQL)
                              v_ventas_tiendas
                              v_metabase_rentabilidad
                              [futuro] v_gastos_clasificados
                              [futuro] v_kpis_diarios
                                    │
                                    ▼
                              Metabase (localhost:3000)
                              4 dashboards, 26+ cards
                              SQL nativo → PostgreSQL
```

---

## 2. Flujo de Clasificación de Gastos

```
gastos.tipo_gasto (raw del portal)
        │
        ▼ clasificador.py
        │
        ├── Leer reglas_clasificacion ORDER BY prioridad ASC
        │   (keyword, categoria, prioridad, activa)
        │
        ├── Para cada gasto WHERE tipo_gasto_auto IS NULL:
        │   ├── Normalizar descripcion (lowercase, sin tildes)
        │   ├── Buscar primera regla que matchea (LIKE %keyword%)
        │   └── UPDATE gastos SET tipo_gasto_auto = categoria
        │
        └── gastos.tipo_gasto_auto (clasificado)

-- En queries: COALESCE(tipo_gasto_auto, tipo_gasto, 'SIN CLASIFICAR')
```

---

## 3. Flujo de Detección de Anomalías (auditor.py)

```
ventas (por fecha, sucursal)
gastos (por fecha, sucursal)
        │
        ▼ auditor.py
        │
        ├── Días sin reporte: fechas_esperadas - fechas_con_datos
        ├── Sucursales sin datos en ventana
        ├── Ratio gasto/venta fuera de rango
        ├── Gastos individuales > umbral
        └── Faltante de caja: vtas_efectivo vs gastos_declarados
                │
                ▼ Output
        Log en scraper.log + stdout
        [futuro] → alertas email/Telegram
```

---

## 4. Flujo de Retry

```
Error en AgentX durante pipeline principal
        │
        ▼ RetryAgent.log_failure()
        │
        └── scratch/retry_queue.json
            {sucursal, tipo, fecha, intentos: 1}

Siguiente ejecución: python src/main.py retry
        │
        ▼ RetryAgent.run_pending(orchestrator)
        │
        ├── Para cada item en retry_queue:
        │   ├── Si auth error: re-login primero
        │   ├── Backoff: 1s, 2s, 4s (exponencial)
        │   ├── Máx 3 intentos
        │   └── Si éxito: eliminar de queue
        └── Si 3 fallos: log y dejar en queue (alerta manual)
```

---

## 5. Flujo de Metabase API (mantenimiento)

```
fix_metabase_reports.py
        │
        ├── POST /api/session → SESSION_TOKEN
        │
        ├── Para cada card en CARD_DEFINITIONS:
        │   ├── GET /api/card/:id → estado actual
        │   ├── Comparar con definición objetivo
        │   └── PUT /api/card/:id → actualizar si difiere
        │
        └── Para cada dashboard en DASHBOARD_DEFINITIONS:
            ├── GET /api/dashboard/:id
            ├── Actualizar layout y click behavior
            └── PUT /api/dashboard/:id

-- IMPORTANTE: urllib.request únicamente (no requests)
```

---

## 6. Trazabilidad de un Registro

**¿Cómo llega un gasto de una sucursal a un card de Metabase?**

```
Portal Datalive (día D, sucursal X)
    → AntiFraudeAgent descarga Gastos_por_periodo_X.xls
    → ./descargas/anti_fraude/DDMMYYYY_Gastos_por_periodo_X.xls
    → consolidador.py lee con pd.read_html()
    → Normaliza: fecha → DATE, sucursal → match con tiendas.nombre_datalive
    → database.py INSERT INTO gastos (fecha, sucursal, descripcion, monto, ...)
    → clasificador.py UPDATE gastos SET tipo_gasto_auto = 'Sueldos' WHERE ...
    → PostgreSQL tabla gastos (fecha DATE, sucursal TEXT, tipo_gasto_auto TEXT)
    → Vista v_gastos_clasificados JOIN dim_fechas + tiendas
    → Metabase Card "Gastos — Ratio por Sucursal" consulta la vista
    → Dashboard Anti-Fraude muestra el dato al auditor
```

**Tiempo total del ciclo:** ~15 minutos (scraping) + inmediato (Metabase consulta en tiempo real)
