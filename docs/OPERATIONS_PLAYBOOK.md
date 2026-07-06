# 📘 Operations Playbook: Alta de Nuevos Clientes (Tenants)

Bienvenido al manual operativo de AuditFlow. Esta guía explica cómo usar el CLI automatizado para registrar un nuevo cliente (tenant) en el sistema. Gracias a nuestra arquitectura Multi-Tenant con **Row-Level Security (RLS)** y asilamiento de esquemas, este proceso se realiza en **segundos y garantiza el aislamiento total de los datos**.

---

## 🚀 Cómo dar de alta a un cliente

Hemos unificado las tareas de Backend (PostgreSQL) y de Business Intelligence (Metabase) en un solo comando: `onboard_tenant.py`.

### 1. Requisitos Previos

Antes de ejecutar el script, asegúrate de:
1. Estar posicionado en la raíz del proyecto.
2. Contar con acceso de red hacia la instancia de base de datos (Postgres) y de Metabase.
3. Si tus credenciales de Metabase o la URL difieren de la configuración local, debes exportar las siguientes variables de entorno:

```bash
export MB_URL="https://metabase.agilearning.net"
export MB_ADMIN_EMAIL="admin@midominio.com"
export MB_ADMIN_PASSWORD="super_password"
```

### 2. Ejecución del Onboarding CLI

Ejecuta el script proporcionado en la carpeta `scripts/`, pasando como argumento el `--slug`. **El slug debe ser un identificador corto, único, sin espacios ni caracteres especiales** (ej: `tde`, `cliente_a`).

```bash
python scripts/onboard_tenant.py --slug mi_nuevo_cliente
```

### 3. ¿Qué automatiza este script?

Bajo el capó, el CLI dispara una orquestación que cumple con:

1. **Tabla de Control (Master)**: Inserta la información del cliente en la tabla `tenants` (ubicada en el esquema `public`), marcándolo activo e inicializando su configuración en formato JSON (como su correo de contacto).
2. **Setup Híbrido (Schema + RLS)**: 
   - Crea un esquema dedicado (ej. `tenant_mi_nuevo_cliente`).
   - Aplica los DDLs y migraciones base para construir las tablas vacías necesarias.
   - Aplica recursivamente las políticas de seguridad **Row-Level Security** para protección hermética en caso de que alguna vez se consoliden los datos o la query no apunte explícitamente al esquema correcto.
3. **Onboarding de Metabase (Integración API)**: 
   - Genera una **Colección** dedicada en el Dashboard de Metabase para este cliente.
   - Crea automáticamente la cuenta de **Usuario Administrador** con el email y credenciales temporales, facilitando el acceso inmediato.

---

### 4. Checklist Posterior al Despliegue

Cuando el comando indique `🎉 ONBOARDING FINALIZADO EXITOSAMENTE 🎉`, debes:

- [ ] Entrar temporalmente a Metabase como Super-Admin y corroborar que el nuevo Usuario y Colección existan y tengan el *Data Sandboxing* correctamente ruteado (Grupo de Acceso asociado).
- [ ] Entregar la contraseña temporal (`TempPassMinuevocliente2026!`) al cliente utilizando un medio seguro (gestor de contraseñas, Vault o enlace destructible 1-time-use).
- [ ] Solicitarle al cliente que, en su primer inicio de sesión en Metabase, cambie inmediatamente la contraseña.
