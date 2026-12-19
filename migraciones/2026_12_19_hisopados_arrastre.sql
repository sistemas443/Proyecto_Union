-- ============================================================================
-- Procedimientos Lotes: Hisopados de arrastre
--
-- Reportes con múltiples muestras y fotos por muestra.
-- Reversible:
--   DROP TABLE IF EXISTS hisopados_fotos;
--   DROP TABLE IF EXISTS hisopados_muestras;
--   DROP TABLE IF EXISTS hisopados_reportes;
-- ============================================================================

BEGIN;

CREATE TABLE IF NOT EXISTS hisopados_reportes (
    id                 serial PRIMARY KEY,
    id_lote            integer NOT NULL REFERENCES cabecera_lotes(id) ON DELETE RESTRICT,
    lote               varchar(30) NOT NULL,
    fecha              date NOT NULL,
    galpon             varchar(120),
    laboratorio        varchar(150),
    observaciones      text,
    creado_por         integer REFERENCES usuarios(id),
    creado_en          timestamptz NOT NULL DEFAULT now(),
    editado_por        integer REFERENCES usuarios(id),
    editado_en         timestamptz,
    eliminado_por      integer REFERENCES usuarios(id),
    eliminado_en       timestamptz,
    eliminado_motivo   text
);

CREATE INDEX IF NOT EXISTS ix_hisopados_reportes_fecha
    ON hisopados_reportes (fecha DESC, id DESC)
    WHERE eliminado_en IS NULL;

CREATE INDEX IF NOT EXISTS ix_hisopados_reportes_lote
    ON hisopados_reportes (id_lote)
    WHERE eliminado_en IS NULL;

COMMENT ON TABLE hisopados_reportes IS
    'Cabecera de reportes de hisopados de arrastre por lote';

CREATE TABLE IF NOT EXISTS hisopados_muestras (
    id                 serial PRIMARY KEY,
    id_reporte         integer NOT NULL REFERENCES hisopados_reportes(id) ON DELETE CASCADE,
    orden              smallint NOT NULL DEFAULT 1 CHECK (orden BETWEEN 1 AND 500),
    tipo_muestra       varchar(120) NOT NULL DEFAULT 'Hisopado de arrastre',
    sitio              varchar(200) NOT NULL,
    resultado          varchar(12) NOT NULL DEFAULT 'pendiente'
                       CHECK (resultado IN ('positivo', 'negativo', 'pendiente')),
    serotipo           varchar(150),
    observaciones      text,
    eliminado_por      integer REFERENCES usuarios(id),
    eliminado_en       timestamptz
);

CREATE INDEX IF NOT EXISTS ix_hisopados_muestras_reporte
    ON hisopados_muestras (id_reporte)
    WHERE eliminado_en IS NULL;

COMMENT ON TABLE hisopados_muestras IS
    'Muestras (sitio/punto y resultado) de cada reporte de hisopados de arrastre';

CREATE TABLE IF NOT EXISTS hisopados_fotos (
    id                 serial PRIMARY KEY,
    id_muestra         integer NOT NULL REFERENCES hisopados_muestras(id) ON DELETE CASCADE,
    ruta               varchar(255) NOT NULL,
    nombre_original    varchar(255),
    mime               varchar(80) NOT NULL,
    tamano_bytes       integer NOT NULL CHECK (tamano_bytes > 0),
    subido_por         integer REFERENCES usuarios(id),
    subido_en          timestamptz NOT NULL DEFAULT now(),
    eliminado_por      integer REFERENCES usuarios(id),
    eliminado_en       timestamptz
);

CREATE INDEX IF NOT EXISTS ix_hisopados_fotos_muestra
    ON hisopados_fotos (id_muestra)
    WHERE eliminado_en IS NULL;

COMMENT ON TABLE hisopados_fotos IS
    'Fotos adjuntas a cada muestra de hisopado de arrastre';

COMMIT;
