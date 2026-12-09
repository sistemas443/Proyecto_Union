-- ============================================================================
-- Soporte offline para Evaluacion del Sistema Digestivo (Semana 6 y 12)
--
-- Agrega idempotencia para la sincronizacion desde tablets:
--   * id_cliente en la cabecera y en las aves
--   * origen online/offline
-- No borra ni modifica registros existentes.
-- ============================================================================

BEGIN;

ALTER TABLE digestivo_evaluaciones
    ADD COLUMN IF NOT EXISTS id_cliente uuid;

ALTER TABLE digestivo_evaluaciones
    ADD COLUMN IF NOT EXISTS origen varchar(12) NOT NULL DEFAULT 'online';

DO $$
BEGIN
    IF NOT EXISTS (
        SELECT 1 FROM pg_constraint
        WHERE conname = 'ux_digestivo_eval_cliente'
    ) THEN
        ALTER TABLE digestivo_evaluaciones
            ADD CONSTRAINT ux_digestivo_eval_cliente UNIQUE (id_cliente);
    END IF;
END $$;

DO $$
BEGIN
    IF NOT EXISTS (
        SELECT 1 FROM pg_constraint
        WHERE conname = 'chk_digestivo_eval_origen'
    ) THEN
        ALTER TABLE digestivo_evaluaciones
            ADD CONSTRAINT chk_digestivo_eval_origen
            CHECK (origen IN ('online', 'offline'));
    END IF;
END $$;

ALTER TABLE digestivo_aves
    ADD COLUMN IF NOT EXISTS id_cliente uuid;

-- Los ceros del formulario representan datos omitidos y el backend los
-- convierte en NULL. Se permite NULL sin tocar los registros existentes.
ALTER TABLE digestivo_aves
    ALTER COLUMN peso_ave_g DROP NOT NULL,
    ALTER COLUMN longitud_ave_cm DROP NOT NULL,
    ALTER COLUMN longitud_patas_cm DROP NOT NULL,
    ALTER COLUMN peso_bolsa_g DROP NOT NULL,
    ALTER COLUMN tamano_bolsa DROP NOT NULL,
    ALTER COLUMN peso_bazo_g DROP NOT NULL,
    ALTER COLUMN longitud_intestino_cm DROP NOT NULL,
    ALTER COLUMN peso_molleja_g DROP NOT NULL;

DO $$
BEGIN
    IF NOT EXISTS (
        SELECT 1 FROM pg_constraint
        WHERE conname = 'ux_digestivo_ave_cliente'
    ) THEN
        ALTER TABLE digestivo_aves
            ADD CONSTRAINT ux_digestivo_ave_cliente UNIQUE (id_cliente);
    END IF;
END $$;

COMMIT;
