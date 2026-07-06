
-- Even more robust normalization
CREATE OR REPLACE FUNCTION normalize_store_name(t TEXT) RETURNS TEXT AS $$
DECLARE
    result TEXT;
BEGIN
    result := LOWER(TRIM(t));
    -- Fix encoding issues
    result := REPLACE(result, 'ã©', 'é');
    result := REPLACE(result, 'ã¡', 'á');
    result := REPLACE(result, 'ã­', 'í');
    result := REPLACE(result, 'ã³', 'ó');
    result := REPLACE(result, 'ãº', 'ú');
    result := REPLACE(result, 'ã±', 'ñ');
    -- Standardize accents to base letters (manual unaccent)
    result := REPLACE(result, 'á', 'a');
    result := REPLACE(result, 'é', 'e');
    result := REPLACE(result, 'í', 'i');
    result := REPLACE(result, 'ó', 'o');
    result := REPLACE(result, 'ú', 'u');
    result := REPLACE(result, 'ñ', 'n');
    -- Remove common separators
    result := REPLACE(result, '_', '');
    result := REPLACE(result, ' ', '');
    result := REPLACE(result, '.', '');
    result := REPLACE(result, '-', '');
    RETURN result;
END;
$$ LANGUAGE plpgsql IMMUTABLE;
