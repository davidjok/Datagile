# 🤖 Scraper & Auditor Datalive — AuditFlow System

> Sistema integral de descarga, auditoría y visualización de datos operativos para 48 sucursales.

---

## 🎯 Objetivo

Automatizar la extracción de datos desde el panel web de Datalive (sin API oficial) para alimentar una base de datos centralizada que permita el análisis forense, detección de fraude y monitoreo de ventas en tiempo real.

**Resultado:** Base de datos PostgreSQL (`datalive`) siempre actualizada con ventas, comandas, gastos, decomisos e ingresos de mercadería, con soporte para doble escritura y sincronización en tiempo real.

---

## 🏗️ Arquitectura del Sistema

```
scraper_datalive/
├── main.py               # Orquestador diario (Ventas, Comandas, Anti-Fraude)
├── config.py             # Configuración central, credenciales y sucursales
├── agents/               # Agentes especializados por tipo de reporte
│   ├── report_agent.py   # Ventas y Comandas consolidadas
│   ├── anti_fraude_agent.py # Gastos AF, Decomisos, Productos Beta (Optimizado)
│   └── auth_agent.py     # Gestión de sesión y login
├── core/                 # Núcleo del scraper (Browser Playwright, Logger)
├── dashboard/            # Visualización (Streamlit)
│   ├── app.py           # Dashboard principal (AuditFlow Premium UI)
├── auditor.py            # Motor de detección de anomalías y fraudes
├── consolidador.py       # Pipeline de ingesta: Limpieza, Deduplicación y SQL
├── exporter_looker.py    # Generador de datasets CSV para Google Looker Studio
└── cleanup_duplicates.py # Utilidad de mantenimiento de integridad de datos
```

---

## 📊 Pipeline de Datos

1. **Extracción (Scraper)**: 
   - **Optimización Multisucursal**: El sistema ahora utiliza una estrategia de "Consolidado Total", descargando todos los puntos de venta en una sola operación cuando el portal lo permite, reduciendo el tiempo de ejecución en un 80%.
   - **Anti-Fraude**: Navegación automatizada con selección de filtros críticos (Gastos, Decomisos, Pagos y Sueldos).
2. **Transformación e Ingesta (Consolidador)**:
    - **Deduplicación Inteligente**: Algoritmos avanzados para detectar y eliminar registros duplicados en gastos y ventas basados en hashes únicos.
    - **Soporte Forense**: Ingesta de reportes de gastos con desglose por grupo, tipo y observación.
    - **Normalización**: Limpieza de nombres de sucursales y tipos de comprobantes.
3. **Análisis y Auditoría**:
    - **Motor Auditor**: Compara automáticamente las ventas declaradas vs. los gastos y arqueos de caja para detectar faltantes de efectivo.
4. **Visualización (Dashboard & BI)**:
   - **Streamlit**: Panel interactivo local con estética AuditFlow (modo oscuro, KPIs críticos).
   - **Looker Studio**: Sincronización mediante CSV para reportes compartibles y dashboards ejecutivos en la nube.

---

## 🏪 Cobertura de Sucursales (48)

Monitoreo total de la red: Sucursales propias, Franquicias y CD (Abasto, Avellaneda, Belgrano, Caballito, La Plata, Neuquén, Rosario, etc.).

---

## ⚙️ Configuración y Uso

### Ejecución Diaria
```bash
# Ejecutar todo el pipeline (Descarga + Auditoría + Looker Export)
./venv/bin/python main.py todos
```

### Dashboard
```bash
cd dashboard && streamlit run app.py
```

---

## 🛠️ Herramientas de Mantenimiento

- `cleanup_duplicates.py`: Limpia la base de datos de posibles entradas duplicadas por ejecuciones manuales.
- `descarga_historica.py`: Recuperación de datos de meses anteriores.
- `reparador.py`: Herramienta para corregir inconsistencias en los esquemas de datos.

---

## 📈 Roadmap (Logros Recientes)
- [x] **Estrategia "All Branches"**: Reducción drástica del tiempo de scraping.
- [x] **Integración AuditFlow**: UI de alto impacto visual para el equipo de finanzas.
- [x] **Exportador BI**: Integración nativa con Google Looker Studio.
- [x] **Detección de Fraude**: Reglas automáticas para identificar discrepancias de efectivo.
- [ ] Integración de alertas automáticas vía Telegram/WhatsApp.
- [ ] Análisis predictivo de mermas y decomisos.
