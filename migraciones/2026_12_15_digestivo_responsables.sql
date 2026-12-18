-- ============================================================================
-- Evaluacion de sistema digestivo: cuidador, responsable y quien diligencia
--
-- Agrega:
--   * catalogo_quien_diligencia: catalogo reutilizable para "Quien diligencia
--     la evaluacion".
--   * Columnas anulables en digestivo_evaluaciones para no romper registros
--     existentes ni historicos.
--
-- Reversible:
--   DROP INDEX IF EXISTS ux_cuidador_aves_nombre_norm;
--   DROP INDEX IF EXISTS ux_catalogo_responsables_nombre_norm;
--   DROP INDEX IF EXISTS ux_catalogo_quien_diligencia_nombre_norm;
--   ALTER TABLE digestivo_evaluaciones DROP COLUMN IF EXISTS id_quien_diligencia;
--   ALTER TABLE digestivo_evaluaciones DROP COLUMN IF EXISTS id_responsable;
--   ALTER TABLE digestivo_evaluaciones DROP COLUMN IF EXISTS id_cuidador;
--   DROP TABLE IF EXISTS catalogo_quien_diligencia;
-- ============================================================================

BEGIN;

CREATE TABLE IF NOT EXISTS catalogo_quien_diligencia (
    id         serial PRIMARY KEY,
    nombre     varchar(150) NOT NULL UNIQUE,
    activo     boolean NOT NULL DEFAULT true,
    creado_en  timestamptz NOT NULL DEFAULT now()
);

COMMENT ON TABLE catalogo_quien_diligencia IS
    'Catalogo reutilizable de personas que diligencian evaluaciones.';

-- Unicidad de nombres sin distinguir mayusculas/minusculas ni espacios externos.
CREATE UNIQUE INDEX IF NOT EXISTS ux_cuidador_aves_nombre_norm
    ON cuidador_aves (LOWER(TRIM(nombre)));

CREATE UNIQUE INDEX IF NOT EXISTS ux_catalogo_responsables_nombre_norm
    ON catalogo_responsables (LOWER(TRIM(nombre)));

CREATE UNIQUE INDEX IF NOT EXISTS ux_catalogo_quien_diligencia_nombre_norm
    ON catalogo_quien_diligencia (LOWER(TRIM(nombre)));

ALTER TABLE digestivo_evaluaciones
    ADD COLUMN IF NOT EXISTS id_cuidador integer
        REFERENCES cuidador_aves(id) ON DELETE SET NULL,
    ADD COLUMN IF NOT EXISTS id_responsable integer
        REFERENCES catalogo_responsables(id) ON DELETE SET NULL,
    ADD COLUMN IF NOT EXISTS id_quien_diligencia integer
        REFERENCES catalogo_quien_diligencia(id) ON DELETE SET NULL;

CREATE INDEX IF NOT EXISTS ix_digestivo_eval_cuidador
    ON digestivo_evaluaciones (id_cuidador);

CREATE INDEX IF NOT EXISTS ix_digestivo_eval_responsable
    ON digestivo_evaluaciones (id_responsable);

CREATE INDEX IF NOT EXISTS ix_digestivo_eval_quien_diligencia
    ON digestivo_evaluaciones (id_quien_diligencia);

COMMIT;
