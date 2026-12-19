-- ============================================================================
-- Hisopados de arrastre: estructura real del formato de laboratorio
--
-- Las tablas estaban vacias. Se reemplazan por la estructura que coincide con
-- el HISTORICO HISOPADOS de las sedes (galpones) y con las evaluaciones de
-- Anaconda y Clasificadora.
--
-- Reversible: volver a ejecutar la migracion 2026_12_19_hisopados_arrastre.sql
-- ============================================================================

BEGIN;

DROP TABLE IF EXISTS hisopados_fotos;
DROP TABLE IF EXISTS hisopados_muestras;
DROP TABLE IF EXISTS hisopados_reportes;

CREATE TABLE hisopados_reportes (
    id                 serial PRIMARY KEY,
    zona               varchar(20) NOT NULL
                       CHECK (zona IN ('galpones', 'anaconda', 'clasificadora')),
    sede               varchar(20)
                       CHECK (sede IS NULL OR sede IN ('LOURDES', 'VARGAS')),
    fecha              date NOT NULL,
    proceso            varchar(80) NOT NULL,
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

CREATE INDEX IF NOT EXISTS ix_hisopados_reportes_zona
    ON hisopados_reportes (zona, sede)
    WHERE eliminado_en IS NULL;

COMMENT ON TABLE hisopados_reportes IS
    'Cabecera de una jornada de hisopados por zona, sede, fecha y proceso';

CREATE TABLE hisopados_muestras (
    id                        serial PRIMARY KEY,
    id_reporte                integer NOT NULL REFERENCES hisopados_reportes(id) ON DELETE CASCADE,
    orden                     smallint NOT NULL DEFAULT 1 CHECK (orden BETWEEN 1 AND 500),
    lugar                     varchar(160) NOT NULL,
    punto                     varchar(160),
    salmonella_deteccion      varchar(30),
    salmonella_recuento       integer CHECK (salmonella_recuento IS NULL OR salmonella_recuento >= 0),
    escherichia_deteccion     varchar(30),
    escherichia_recuento      integer CHECK (escherichia_recuento IS NULL OR escherichia_recuento >= 0),
    coliformes_deteccion      varchar(30),
    coliformes_recuento       integer CHECK (coliformes_recuento IS NULL OR coliformes_recuento >= 0),
    pseudomonas_deteccion     varchar(30),
    pseudomonas_cultivo       varchar(200),
    mohos_deteccion           varchar(30),
    mohos_recuento            integer CHECK (mohos_recuento IS NULL OR mohos_recuento >= 0),
    hongos                    varchar(300),
    eliminado_por             integer REFERENCES usuarios(id),
    eliminado_en              timestamptz
);

CREATE INDEX IF NOT EXISTS ix_hisopados_muestras_reporte
    ON hisopados_muestras (id_reporte)
    WHERE eliminado_en IS NULL;

CREATE INDEX IF NOT EXISTS ix_hisopados_muestras_lugar
    ON hisopados_muestras (lugar)
    WHERE eliminado_en IS NULL;

COMMENT ON TABLE hisopados_muestras IS
    'Mediciones por lugar/punto: galpones, anaconda o clasificadora';

CREATE TABLE hisopados_fotos (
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

COMMIT;
