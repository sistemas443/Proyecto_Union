-- ============================================================================
-- Hisopados: observaciones por muestra
-- Permite conservar notas del laboratorio (por ejemplo "No se tomó").
-- ============================================================================

BEGIN;

ALTER TABLE hisopados_muestras
    ADD COLUMN IF NOT EXISTS observaciones varchar(400);

COMMIT;
