CREATE TABLE IF NOT EXISTS tenants (
    id SERIAL PRIMARY KEY,
    slug VARCHAR(50) UNIQUE NOT NULL,
    db_schema VARCHAR(63) NOT NULL,
    active BOOLEAN DEFAULT TRUE,
    config_json JSONB DEFAULT '{}'::jsonb,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
);

-- Insertar tenant por defecto para mantener compatibilidad hacia atrás
INSERT INTO tenants (slug, db_schema, config_json)
VALUES ('default', 'public', '{}'::jsonb)
ON CONFLICT (slug) DO NOTHING;
