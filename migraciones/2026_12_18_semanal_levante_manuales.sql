-- ============================================================================
-- Semanal levante: recordar ediciones manuales de Kilos, Mort y Sel
--
-- Igual que otros_manual: si el usuario edita o borra una de estas celdas en
-- la tabla semanal, el recalculo no la sobrescribe con la suma del diario.
-- Las filas sin la bandera siguen consolidando automaticamente desde
-- data_diario.
--
-- Reversible:
--   ALTER TABLE semanal_levante
--       DROP COLUMN IF EXISTS kilos_manual,
--       DROP COLUMN IF EXISTS mort_manual,
--       DROP COLUMN IF EXISTS sel_manual;
-- ============================================================================

BEGIN;

ALTER TABLE semanal_levante
    ADD COLUMN IF NOT EXISTS kilos_manual boolean NOT NULL DEFAULT false,
    ADD COLUMN IF NOT EXISTS mort_manual boolean NOT NULL DEFAULT false,
    ADD COLUMN IF NOT EXISTS sel_manual boolean NOT NULL DEFAULT false;

COMMIT;
