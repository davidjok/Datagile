# 🔬 RTIC - Control de Mando CFO
## Guía de Configuración en Metabase Local (localhost:3001)

Este documento es una guía paso a paso para configurar el panel **"RTIC - Control de Mando CFO"** en Metabase de manera local. Sirve para evaluar de forma paralela el rendimiento financiero y auditorías forenses antes de cualquier despliegue.

---

## 📋 Pre-requisitos de Base de Datos
Antes de comenzar la configuración en la interfaz de Metabase, asegúrate de que las vistas del pipeline de auditoría estén creadas y pobladas en tu base de datos local `datalive_test` (Host: `localhost`, Puerto: `5435` o `5432` según configuración local):
- [ ] `v_ebitda_operativo`
- [ ] `v_reconciliacion_caja`
- [ ] `v_triangulacion_merma`
- [ ] `v_auditoria_proveedores`
- [ ] `v_store_scoring_v2`

---

## 🎛️ Sección 1: Filtros Globales del Dashboard
Para permitir un análisis interactivo por parte del equipo directivo, el dashboard debe contar con **4 filtros globales** mapeados directamente a las variables SQL de las preguntas (Cards).

### 1. Crear los Filtros en la Interfaz:
1. En la parte superior derecha del Dashboard, haz clic en **"Edit dashboard"** (icono de lápiz).
2. Haz clic en **"Add a filter"** (icono de embudo).
3. Configura los siguientes 4 filtros:

| Nombre del Filtro | Tipo de Filtro en Metabase | Comportamiento Sugerido |
| :--- | :--- | :--- |
| **Fecha Inicio** | Date (Single Date) | Fecha de inicio del período de auditoría. |
| **Fecha Fin** | Date (Single Date) | Fecha de fin del período de auditoría. |
| **Modelo** | Category | Filtrar por tipo de tienda (`PROPIO`, `FRANQUICIADO`). |
| **Sucursal** | Category | Filtrar por sucursal específica. |

### 2. Mapear Filtros a las Variables de las Cards:
Para cada una de las 6 preguntas añadidas, vincula el filtro del Dashboard con la variable correspondiente de la consulta SQL:
- [ ] Vincular **Fecha Inicio** ➡️ variable `{{fecha_inicio}}` (Tipo: Date).
- [ ] Vincular **Fecha Fin** ➡️ variable `{{fecha_fin}}` (Tipo: Date).
- [ ] Vincular **Modelo** ➡️ variable `{{modelo}}` (Tipo: Text/String).
- [ ] Vincular **Sucursal** ➡️ variable `{{sucursal}}` (Tipo: Text/String).

---

## 📊 Sección 2: Configuración de Visualizaciones (Las 6 Cards)

### 1. EBITDA Margin (Gauge)
* **Consulta**: [01_ebitda_margin.sql](file:///Users/david.jok/Library/CloudStorage/OneDrive-Personal/04- Softwares/scraper_datalive/metabase_setup/rtic_cfo/01_ebitda_margin.sql)
* **Visualización**: `Gauge` (Velocímetro).
* **Configuración del Gráfico**:
  - [ ] **Value**: `EBITDA Margin (%)`.
  - [ ] **Rangos de Color**:
    - **0% a 5.0%**: Rojo Brillante (`#E53E3E`) — *Margen Crítico (Pérdida/Riesgo)*.
    - **5.0% a 15.0%**: Amarillo/Naranja (`#D69E2E`) — *Margen Marginal*.
    - **15.0% a 100.0%**: Verde Esmeralda (`#38A169`) — *Margen Objetivo (Rentable)*.
  - [ ] **Target Line**: Habilitar línea objetivo en `15.0%`.
  - [ ] **Format**: Porcentaje con 1 decimal.

### 2. Sales vs COGS (Combo Chart)
* **Consulta**: [02_sales_vs_cogs.sql](file:///Users/david.jok/Library/CloudStorage/OneDrive-Personal/04- Softwares/scraper_datalive/metabase_setup/rtic_cfo/02_sales_vs_cogs.sql)
* **Visualización**: `Combo Chart` (Barras + Líneas).
* **Configuración del Gráfico**:
  - [ ] **X-Axis**: `Mes` (Formato fecha: Año-Mes).
  - [ ] **Y-Axis (Izquierdo - Barras)**:
    - `Ventas ($)` ➡️ Color: Azul Marino Oscuro (`#1E3A8A`).
    - `COGS ($)` ➡️ Color: Gris Acero (`#4B5563`).
  - [ ] **Y-Axis (Derecho - Línea)**:
    - `COGS %` ➡️ Color: Naranja Contraste (`#F59E0B`), estilo de línea gruesa con puntos marcados.
  - [ ] **Format**: Eje izquierdo en Moneda ARS (`$#,##0`), Eje derecho en Porcentaje (`%`).

### 3. Total Cash Skimming (Number)
* **Consulta**: [03_total_cash_skimming.sql](file:///Users/david.jok/Library/CloudStorage/OneDrive-Personal/04- Softwares/scraper_datalive/metabase_setup/rtic_cfo/03_total_cash_skimming.sql)
* **Visualización**: `Number` (Tarjeta Numérica).
* **Configuración del Gráfico**:
  - [ ] **Field**: `Total Cash Skimming ($)`.
  - [ ] **Format**: Moneda ARS, 0 decimales (`$#,##0`).
  - [ ] **Color de Alerta**:
    - Si el valor es `> 0`: Mostrar en Rojo Oscuro Alerta (`#9B2C2C`) indicando fuga activa de efectivo.
    - Si el valor es `0` o inferior: Mostrar en Gris Neutro.
  - [ ] **Label**: Cambiar el nombre del bloque a "Cash Skimming Estimado (Fuga IVA)".

### 4. Shrinkage Stacked (Bar Chart)
* **Consulta**: [04_shrinkage_stacked.sql](file:///Users/david.jok/Library/CloudStorage/OneDrive-Personal/04- Softwares/scraper_datalive/metabase_setup/rtic_cfo/04_shrinkage_stacked.sql)
* **Visualización**: `Bar Chart (Stacked)` (Gráfico de barras apiladas).
* **Configuración del Gráfico**:
  - [ ] **X-Axis**: `Sucursal / Producto`.
  - [ ] **Y-Axis**: `Unidades`.
  - [ ] **Series (Apilamiento en orden)**:
    - `Unidades Vendidas` ➡️ Color: Verde Muted (`#48BB78`).
    - `Unidades Decomisadas` ➡️ Color: Amarillo Claro (`#ECC94B`).
    - `Gap Sin Explicar` ➡️ Color: Rojo Intenso (`#F56565`).
  - [ ] **Format**: Mostrar etiquetas de valores absolutos dentro de las pilas (opcional para legibilidad rápida).

### 5. Supplier Price Drift (Row Chart)
* **Consulta**: [05_supplier_price_drift.sql](file:///Users/david.jok/Library/CloudStorage/OneDrive-Personal/04- Softwares/scraper_datalive/metabase_setup/rtic_cfo/05_supplier_price_drift.sql)
* **Visualización**: `Row Chart` (Gráfico de barras horizontales).
* **Configuración del Gráfico**:
  - [ ] **X-Axis**: `Drift Promedio (%)`.
  - [ ] **Y-Axis**: `Proveedor`.
  - [ ] **Formato Condicional / Color**:
    - Asignar una paleta donde las barras con valores de `Drift > 8.0%` tengan colores cálidos (Naranja/Rojo) y valores negativos (descuentos) aparezcan en verde.
  - [ ] **Target Line**: Línea vertical de referencia en `8.0%` (límite del warning corporativo).

### 6. Risk Matrix (Pivot Table)
* **Consulta**: [06_risk_matrix.sql](file:///Users/david.jok/Library/CloudStorage/OneDrive-Personal/04- Softwares/scraper_datalive/metabase_setup/rtic_cfo/06_risk_matrix.sql)
* **Visualización**: `Pivot Table` (Tabla Dinámica).
* **Configuración del Gráfico**:
  - [ ] **Rows (Filas)**: `Supervisor` ➡️ `Sucursal`.
  - [ ] **Columns (Columnas)**: `Severidad` (CRÍTICO / ATENCIÓN / SALUDABLE).
  - [ ] **Values (Valores)**: `Average of Health Score` y `Average of Delta 28d`.
  - [ ] **Formato Condicional**:
    - Escala de color sobre la celda de `Health Score`:
      - Inferior a 40: Rojo suave.
      - Entre 40 y 79: Amarillo/Naranja suave.
      - 80 o superior: Verde suave.

---

## 📐 Sección 3: Layout y Estructura del Dashboard

Para lograr una lectura fluida y ejecutiva (CFO Level), el dashboard se organiza en un grid rígido de **3 Filas Clave**:

```
┌──────────────────────────────────────────────────────────────────────────────────────────────────┐
│                             RTIC - Control de Mando CFO Dashboard                                │
│                   Filtros: [Fecha Inicio] [Fecha Fin] [Modelo] [Sucursal]                        │
├──────────────────────────────────────────────────────────────────────────────────────────────────┤
│ FILA 1: MACRO HEALTH (Salud Financiera de Alto Nivel)                                            │
│  ┌─────────────────────────┐  ┌─────────────────────────┐  ┌──────────────────────────────────┐  │
│  │ Card 1: EBITDA Margen   │  │ Card 3: Total Skimming  │  │ Card 2: Sales vs COGS            │  │
│  │ (Gauge - Ancho: 3)      │  │ (Number - Ancho: 3)     │  │ (Combo Chart - Ancho: 6)         │  │
│  └─────────────────────────┘  └─────────────────────────┘  └──────────────────────────────────┘  │
├──────────────────────────────────────────────────────────────────────────────────────────────────┤
│ FILA 2: BLEED DRIVERS (Principales Fugas de Margen)                                              │
│  ┌──────────────────────────────────────────────┐  ┌──────────────────────────────────────────┐  │
│  │ Card 4: Shrinkage Stacked                    │  │ Card 5: Supplier Price Drift             │  │
│  │ (Stacked Bar Chart - Ancho: 6)               │  │ (Horizontal Row Chart - Ancho: 6)        │  │
│  └──────────────────────────────────────────────┘  └──────────────────────────────────────────┘  │
├──────────────────────────────────────────────────────────────────────────────────────────────────┤
│ FILA 3: ACTIONABLE DRILL-DOWNS (Plan de Acción Operativo)                                        │
│  ┌────────────────────────────────────────────────────────────────────────────────────────────┐  │
│  │ Card 6: Risk Matrix (Pivot Table)                                                          │  │
│  │ (Matriz de Riesgo Operativo - Ancho: 12)                                                   │  │
│  └────────────────────────────────────────────────────────────────────────────────────────────┘  │
└──────────────────────────────────────────────────────────────────────────────────────────────────┘
```

### 📐 Detalles del Grid (Metabase Grid Unit System):
* **Fila 1: Macro Health** (Altura: 5 unidades)
  - **EBITDA Margin**: Posición (col=0, row=0, ancho=4, alto=5).
  - **Total Cash Skimming**: Posición (col=4, row=0, ancho=4, alto=5).
  - **Sales vs COGS**: Posición (col=8, row=0, ancho=8, alto=5).
* **Fila 2: Bleed Drivers** (Altura: 6 unidades)
  - **Shrinkage Stacked**: Posición (col=0, row=5, ancho=8, alto=6).
  - **Supplier Price Drift**: Posición (col=8, row=5, ancho=8, alto=6).
* **Fila 3: Actionable Drill-downs** (Altura: 7 unidades)
  - **Risk Matrix**: Posición (col=0, row=11, ancho=16, alto=7).

---

## 🎯 Cheat Sheet de Validación (A/B Testing en Sandbox)
Una vez armado el dashboard, verifica que se observen los siguientes patrones cargados en tu base de datos de prueba (`datalive_test`):

1. **EBITDA Margin**: El velocímetro debe reflejar la rentabilidad total agregada, con alertas si seleccionas períodos críticos.
2. **Sales vs COGS**: Debe mostrar la evolución del margen de producción.
3. **Cash Skimming**: `TIENDA NORTE` debe reflejar una brecha alarmante del **35-40%** entre ventas POS e IVA. El número de cash skimming total debe acumular la exposición en ARS.
4. **Shrinkage**: `TIENDA CENTRO` con `EMPANADA DE CARNE` debe tener una barra roja dominante que muestre cerca de **100 unidades sin explicar** (el gap).
5. **Supplier Price Drift**: `DISTRIBUIDORA OMEGA` debe saltar al tope del row chart con un drift aproximado del **14%** en mayo de 2026.
6. **Risk Matrix**: `TIENDA SUR` debe aparecer al tope de los riesgos debido a su severo y rápido deterioro del score operacional de salud de 81 a 38.
