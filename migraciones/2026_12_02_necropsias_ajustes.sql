-- ============================================================================
-- Ajuste al módulo Necropsias (posterior a 2026_12_01)
--
-- Permite guardar los hallazgos cuyo Id_Registro no existe en REGISTRO_AVE
-- (17 filas del AppSheet). No se inventan aves: el hallazgo queda sin id_ave
-- y conserva el Id_Registro original en id_origen_ave.
--
-- Aditivo y reversible.
-- ============================================================================

ALTER TABLE necropsia_hallazgo ALTER COLUMN id_ave DROP NOT NULL;
ALTER TABLE necropsia_hallazgo ADD COLUMN IF NOT EXISTS id_origen_ave text;

DO $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM pg_constraint WHERE conname = 'chk_hallazgo_origen') THEN
        ALTER TABLE necropsia_hallazgo
            ADD CONSTRAINT chk_hallazgo_origen
            CHECK (id_ave IS NOT NULL OR id_origen_ave IS NOT NULL);
    END IF;
END $$;

CREATE INDEX IF NOT EXISTS idx_hallazgo_origen_ave
    ON necropsia_hallazgo (id_origen_ave);

COMMENT ON COLUMN necropsia_hallazgo.id_origen_ave IS
    'Id_Registro del ave en AppSheet cuando esa ave no existe en REGISTRO_AVE.';
