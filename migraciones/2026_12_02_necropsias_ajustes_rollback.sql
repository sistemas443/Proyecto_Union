-- ============================================================================
-- ROLLBACK de 2026_12_02_necropsias_ajustes.sql
--
-- La última sentencia (SET NOT NULL) falla si todavía existen hallazgos
-- huérfanos. Es intencional: primero hay que resolverlos o borrarlos.
-- ============================================================================

DROP INDEX IF EXISTS idx_hallazgo_origen_ave;

ALTER TABLE necropsia_hallazgo DROP CONSTRAINT IF EXISTS chk_hallazgo_origen;
ALTER TABLE necropsia_hallazgo DROP COLUMN IF EXISTS id_origen_ave;
ALTER TABLE necropsia_hallazgo ALTER COLUMN id_ave SET NOT NULL;
