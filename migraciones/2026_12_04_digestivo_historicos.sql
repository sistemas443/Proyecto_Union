-- ============================================================================
-- Evaluacion digestiva: soporte de registros historicos incompletos
--
-- Los registros historicos pueden tener campos faltantes (NULL). Los
-- formularios web siguen exigiendo todos los campos y rangos estrictos en la
-- capa de aplicacion. Esta migracion solo relaja las restricciones de la base
-- para permitir importar el historico sin inventar valores.
--
-- Reversible:
--   (volver a NOT NULL y CHECK > 0 cuando no existan registros historicos)
-- ============================================================================

BEGIN;

ALTER TABLE digestivo_evaluaciones
    ADD COLUMN IF NOT EXISTS es_historico boolean NOT NULL DEFAULT false;

ALTER TABLE digestivo_evaluaciones
    ALTER COLUMN peso_prom_origen TYPE varchar(10);

ALTER TABLE digestivo_evaluaciones
    DROP CONSTRAINT IF EXISTS digestivo_evaluaciones_peso_prom_origen_check;

ALTER TABLE digestivo_evaluaciones
    ADD CONSTRAINT digestivo_evaluaciones_peso_prom_origen_check
    CHECK (peso_prom_origen IN ('real', 'tabla', 'importado'));

ALTER TABLE digestivo_aves
    ALTER COLUMN peso_ave_g DROP NOT NULL,
    ALTER COLUMN longitud_ave_cm DROP NOT NULL,
    ALTER COLUMN longitud_patas_cm DROP NOT NULL,
    ALTER COLUMN peso_bolsa_g DROP NOT NULL,
    ALTER COLUMN tamano_bolsa DROP NOT NULL,
    ALTER COLUMN peso_bazo_g DROP NOT NULL,
    ALTER COLUMN longitud_intestino_cm DROP NOT NULL,
    ALTER COLUMN peso_molleja_g DROP NOT NULL,
    ALTER COLUMN indice_bursal DROP NOT NULL,
    ALTER COLUMN porc_molleja DROP NOT NULL,
    ALTER COLUMN ratio_intestino DROP NOT NULL;

ALTER TABLE digestivo_aves DROP CONSTRAINT IF EXISTS digestivo_aves_peso_ave_g_check;
ALTER TABLE digestivo_aves ADD CONSTRAINT digestivo_aves_peso_ave_g_check
    CHECK (peso_ave_g IS NULL OR peso_ave_g > 0);

ALTER TABLE digestivo_aves DROP CONSTRAINT IF EXISTS digestivo_aves_longitud_ave_cm_check;
ALTER TABLE digestivo_aves ADD CONSTRAINT digestivo_aves_longitud_ave_cm_check
    CHECK (longitud_ave_cm IS NULL OR longitud_ave_cm > 0);

ALTER TABLE digestivo_aves DROP CONSTRAINT IF EXISTS digestivo_aves_longitud_patas_cm_check;
ALTER TABLE digestivo_aves ADD CONSTRAINT digestivo_aves_longitud_patas_cm_check
    CHECK (longitud_patas_cm IS NULL OR longitud_patas_cm > 0);

ALTER TABLE digestivo_aves DROP CONSTRAINT IF EXISTS digestivo_aves_peso_bolsa_g_check;
ALTER TABLE digestivo_aves ADD CONSTRAINT digestivo_aves_peso_bolsa_g_check
    CHECK (peso_bolsa_g IS NULL OR peso_bolsa_g > 0);

ALTER TABLE digestivo_aves DROP CONSTRAINT IF EXISTS digestivo_aves_tamano_bolsa_check;
ALTER TABLE digestivo_aves ADD CONSTRAINT digestivo_aves_tamano_bolsa_check
    CHECK (tamano_bolsa IS NULL OR tamano_bolsa BETWEEN 1 AND 8);

ALTER TABLE digestivo_aves DROP CONSTRAINT IF EXISTS digestivo_aves_peso_bazo_g_check;
ALTER TABLE digestivo_aves ADD CONSTRAINT digestivo_aves_peso_bazo_g_check
    CHECK (peso_bazo_g IS NULL OR peso_bazo_g > 0);

ALTER TABLE digestivo_aves DROP CONSTRAINT IF EXISTS digestivo_aves_longitud_intestino_cm_check;
ALTER TABLE digestivo_aves ADD CONSTRAINT digestivo_aves_longitud_intestino_cm_check
    CHECK (longitud_intestino_cm IS NULL OR longitud_intestino_cm > 0);

ALTER TABLE digestivo_aves DROP CONSTRAINT IF EXISTS digestivo_aves_peso_molleja_g_check;
ALTER TABLE digestivo_aves ADD CONSTRAINT digestivo_aves_peso_molleja_g_check
    CHECK (peso_molleja_g IS NULL OR peso_molleja_g > 0);

ALTER TABLE digestivo_aves DROP CONSTRAINT IF EXISTS digestivo_aves_indice_bursal_check;
ALTER TABLE digestivo_aves ADD CONSTRAINT digestivo_aves_indice_bursal_check
    CHECK (indice_bursal IS NULL OR indice_bursal >= 0);

ALTER TABLE digestivo_aves DROP CONSTRAINT IF EXISTS digestivo_aves_porc_molleja_check;
ALTER TABLE digestivo_aves ADD CONSTRAINT digestivo_aves_porc_molleja_check
    CHECK (porc_molleja IS NULL OR porc_molleja >= 0);

ALTER TABLE digestivo_aves DROP CONSTRAINT IF EXISTS digestivo_aves_ratio_intestino_check;
ALTER TABLE digestivo_aves ADD CONSTRAINT digestivo_aves_ratio_intestino_check
    CHECK (ratio_intestino IS NULL OR ratio_intestino >= 0);

COMMIT;
