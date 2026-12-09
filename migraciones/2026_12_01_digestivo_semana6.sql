-- ============================================================================
-- Evaluacion de sistema digestivo del ave (Semana 6 y, mas adelante, Semana 12)
--
-- Crea las tablas del modulo. No carga historico: el Excel se importara despues.
-- Reversible:
--   DROP TABLE IF EXISTS digestivo_fotos;
--   DROP TABLE IF EXISTS digestivo_aves;
--   DROP TABLE IF EXISTS digestivo_evaluaciones;
-- ============================================================================

BEGIN;

-- 1) Cabecera: una evaluacion por lote y semana (solo una activa a la vez).
CREATE TABLE IF NOT EXISTS digestivo_evaluaciones (
    id                 serial PRIMARY KEY,
    id_lote            integer NOT NULL REFERENCES cabecera_lotes(id) ON DELETE RESTRICT,
    lote               varchar(20) NOT NULL,
    semana             smallint NOT NULL CHECK (semana IN (6, 12)),
    fecha              date NOT NULL,
    peso_prom_g        numeric(8, 2) NOT NULL CHECK (peso_prom_g > 0),
    peso_prom_origen   varchar(10) NOT NULL CHECK (peso_prom_origen IN ('real', 'tabla', 'importado')),
    peso_prom_fecha    date,
    n_aves             smallint NOT NULL CHECK (n_aves BETWEEN 1 AND 8),
    observaciones      text,
    creado_por         integer REFERENCES usuarios(id),
    creado_en          timestamptz NOT NULL DEFAULT now(),
    editado_por        integer REFERENCES usuarios(id),
    editado_en         timestamptz,
    eliminado_por      integer REFERENCES usuarios(id),
    eliminado_en       timestamptz,
    eliminado_motivo   text
);

-- Solo bloquea duplicados entre registros activos; al anular se libera el par.
CREATE UNIQUE INDEX IF NOT EXISTS ux_digestivo_eval_activa
    ON digestivo_evaluaciones (id_lote, semana)
    WHERE eliminado_en IS NULL;

CREATE INDEX IF NOT EXISTS ix_digestivo_eval_semana
    ON digestivo_evaluaciones (semana, fecha DESC)
    WHERE eliminado_en IS NULL;

COMMENT ON TABLE digestivo_evaluaciones IS
    'Cabecera de la evaluacion de sistema digestivo por lote y semana';

-- 2) Mediciones por ave. Los valores derivados se guardan calculados para que
--    el historico no cambie si luego se ajusta una formula.
CREATE TABLE IF NOT EXISTS digestivo_aves (
    id                     serial PRIMARY KEY,
    id_evaluacion          integer NOT NULL REFERENCES digestivo_evaluaciones(id) ON DELETE CASCADE,
    numero_ave             smallint NOT NULL CHECK (numero_ave BETWEEN 1 AND 8),
    peso_ave_g             numeric(8, 2) NOT NULL CHECK (peso_ave_g > 0),
    longitud_ave_cm        numeric(6, 2) NOT NULL CHECK (longitud_ave_cm > 0),
    longitud_patas_cm      numeric(6, 2) NOT NULL CHECK (longitud_patas_cm > 0),
    peso_bolsa_g           numeric(6, 2) NOT NULL CHECK (peso_bolsa_g > 0),
    tamano_bolsa           smallint NOT NULL CHECK (tamano_bolsa BETWEEN 1 AND 8),
    peso_bazo_g            numeric(6, 2) NOT NULL CHECK (peso_bazo_g > 0),
    longitud_intestino_cm  numeric(6, 2) NOT NULL CHECK (longitud_intestino_cm > 0),
    peso_molleja_g         numeric(6, 2) NOT NULL CHECK (peso_molleja_g > 0),
    indice_bursal          numeric(10, 4) NOT NULL,
    porc_molleja           numeric(10, 4) NOT NULL,
    ratio_intestino        numeric(10, 4) NOT NULL,
    observacion            text,
    eliminado_en           timestamptz
);

CREATE UNIQUE INDEX IF NOT EXISTS ux_digestivo_ave_activa
    ON digestivo_aves (id_evaluacion, numero_ave)
    WHERE eliminado_en IS NULL;

COMMENT ON TABLE digestivo_aves IS
    'Mediciones de cada ave evaluada (1 a 8 por evaluacion)';

-- 3) Fotos opcionales: maximo 3 por item y ave (bolsa, bazo, molleja, intestino).
CREATE TABLE IF NOT EXISTS digestivo_fotos (
    id               serial PRIMARY KEY,
    id_ave           integer NOT NULL REFERENCES digestivo_aves(id) ON DELETE CASCADE,
    item             varchar(12) NOT NULL CHECK (item IN ('bolsa', 'bazo', 'molleja', 'intestino')),
    orden            smallint NOT NULL CHECK (orden BETWEEN 1 AND 3),
    ruta             varchar(255) NOT NULL,
    nombre_original  varchar(255),
    mime             varchar(80) NOT NULL,
    tamano_bytes     integer NOT NULL CHECK (tamano_bytes > 0),
    subido_por       integer REFERENCES usuarios(id),
    subido_en        timestamptz NOT NULL DEFAULT now(),
    eliminado_en     timestamptz,
    eliminado_por    integer REFERENCES usuarios(id)
);

CREATE UNIQUE INDEX IF NOT EXISTS ux_digestivo_foto_activa
    ON digestivo_fotos (id_ave, item, orden)
    WHERE eliminado_en IS NULL;

CREATE INDEX IF NOT EXISTS ix_digestivo_foto_ave
    ON digestivo_fotos (id_ave);

COMMENT ON TABLE digestivo_fotos IS
    'Fotos opcionales de bolsa, bazo, molleja e intestino por ave';

COMMIT;
