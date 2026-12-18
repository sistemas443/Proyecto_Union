-- ============================================================================
-- Semanal levante: recordar cuando "Otros" fue editado manualmente
--
-- Antes, al borrar o editar "Otros" en /semanal-levante, el recalculo volvia
-- a llenar la celda con la suma de data_diario.otros. La bandera otros_manual
-- conserva la ultima edicion manual (incluido dejarlo en cero) y evita que
-- el recalculo la sobrescriba con los datos diarios.
--
-- Reversible:
--   ALTER TABLE semanal_levante DROP COLUMN IF EXISTS otros_manual;
-- ============================================================================

BEGIN;

ALTER TABLE semanal_levante
    ADD COLUMN IF NOT EXISTS otros_manual boolean NOT NULL DEFAULT false;

COMMIT;
