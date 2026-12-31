-- 2026-12-31: Eliminar los campos Grupo sanguíneo, Factor RH y Religión de colaboradores.
-- También se elimina el catálogo de religiones, que quedó sin uso.
-- Antes de borrar se respalda el contenido en tablas *_backup_20261231.

CREATE TABLE IF NOT EXISTS colaboradores_backup_20261231_rh_religion AS
SELECT id, num_doc, grupo_sanguineo, factor_rh, religion
FROM colaboradores;

DO $$
BEGIN
    IF to_regclass('public.religiones') IS NOT NULL THEN
        EXECUTE 'CREATE TABLE IF NOT EXISTS religiones_backup_20261231 AS SELECT * FROM religiones';
    END IF;
END $$;

ALTER TABLE colaboradores
    DROP COLUMN IF EXISTS grupo_sanguineo,
    DROP COLUMN IF EXISTS factor_rh,
    DROP COLUMN IF EXISTS religion;

DROP TABLE IF EXISTS religiones;
