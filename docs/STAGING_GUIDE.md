# Guía del Entorno de Staging Real y Aislado

Este documento detalla el funcionamiento, control y sincronización de datos para el entorno de Staging aislado en el VPS de Hostinger.

---

## 🏗️ Estructura del Entorno

El entorno de Staging cuenta con sus propios contenedores y volúmenes persistentes completamente independientes de producción:

1.  **Base de Datos (`postgres_staging`)**:
    *   **Puerto Local VPS**: `5432` (mapeado a `127.0.0.1:5434` del host para acceso seguro via túnel SSH).
    *   **Database Operacional**: `postgres_datalive_staging` (Dueño: `staging_user`).
    *   **Database Metabase**: `metabase_staging_internal` (Dueño: `metabase_staging_owner`).
2.  **Metabase (`metabase_staging`)**:
    *   **Puerto Local VPS**: `3000` (mapeado a `127.0.0.1:3001` del host).
    *   **Aislamiento**: Almacena sus dashboards, preguntas y usuarios en la BD `metabase_staging_internal`.

---

## 🕹️ Control del Entorno (Levantar / Bajar Staging)

Para evitar afectar producción, se provee el script `manage_staging.sh` en el raíz del proyecto (copiado a `/root/AuditFlow/` en el VPS).

Ejecuta los siguientes comandos desde el VPS (`/root/AuditFlow`):

*   **Levantar Staging**:
    ```bash
    ./manage_staging.sh up
    ```
*   **Bajar Staging**:
    ```bash
    ./manage_staging.sh down
    ```
*   **Reiniciar Staging**:
    ```bash
    ./manage_staging.sh restart
    ```
*   **Ver Logs en tiempo real**:
    ```bash
    ./manage_staging.sh logs
    ```
*   **Verificar Estado**:
    ```bash
    ./manage_staging.sh status
    ```

---

## 🔄 Sincronización de Datos desde Producción

### 1. Refrescar Datos Operacionales (PostgreSQL)
Para refrescar la base de datos operacional de Staging con una copia fresca de producción (schemas `public` y `cliente_tde`) sin alterar datos reales:

Ejecuta el siguiente comando en el VPS:
```bash
/root/AuditFlow/refresh_staging_data.sh
```
El script se encargará automáticamente de:
1. Hacer un `pg_dump` limpio de las tablas de producción (schemas `public` y `cliente_tde`) usando `breakglass_admin` para bypass de RLS.
2. Limpiar los schemas `public` y `cliente_tde` en `postgres_staging`.
3. Restaurar los datos de producción en Staging.
4. Asignar automáticamente los permisos necesarios al rol `staging_user`.

### 2. Clonar Dashboards y Configuración (Metabase)
Para clonar todos los dashboards, preguntas, usuarios y permisos del Metabase de producción hacia el Metabase de Staging (reconfigurando automáticamente la conexión interna en Staging para que no apunte a producción):

Ejecuta el siguiente comando en el VPS:
```bash
/root/AuditFlow/sync_metabase_metadata.sh
```
El script se encargará de:
1. Detener el contenedor `metabase_staging` temporalmente.
2. Hacer un `pg_dump` de la base de datos interna de Metabase producción.
3. Recrear y restaurar la base de datos interna en `postgres_staging` (`metabase_staging_internal`).
4. Reconfigurar la conexión de origen de Metabase de Staging para que apunte a `postgres_datalive_staging` en el host `postgres-staging` con el rol `staging_user` y su contraseña correspondiente.
5. Iniciar nuevamente `metabase_staging`.

---

## 🔑 Credenciales y Conexiones

### 1. Conexión de Datos (PostgreSQL Staging)
*   **Host**: `localhost` (o `postgres_staging` si se conecta desde otro contenedor en el mismo docker-compose)
*   **Puerto**: `5434` (desde fuera del VPS via túnel SSH) o `5432` (interno del contenedor)
*   **Base de datos**: `postgres_datalive_staging`
*   **Usuario**: `staging_user`
*   **Contraseña**: (Ver la variable `DB_PASSWORD_STAGING` en el archivo `/root/AuditFlow/.env` del VPS)

### 2. Conexión de Metabase de Staging
*   **Acceso Directo**: A través de un túnel SSH apuntando al puerto `3001` del VPS (ej: `http://localhost:3001`).
*   **Acceso vía Reverse Proxy (NPM)**: Si se requiere acceso público/subdominio, añadir un proxy host en el panel de Nginx Proxy Manager que apunte a `http://metabase_staging:3000`.
