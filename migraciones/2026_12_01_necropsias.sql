-- ============================================================================
-- MÓDULO NECROPSIAS Y MORTALIDAD
-- Fase 1: esquema base (aditivo y reversible)
--
-- Base: data_vargas (PostgreSQL 15)
-- No elimina ni renombra nada existente. Solo crea objetos nuevos.
-- Único cambio a una tabla existente: catalogo_responsables (+cargo, +activo).
--
-- Ejecutar SIEMPRE dentro de una transacción (el script lo hace).
-- Rollback: migraciones/2026_12_01_necropsias_rollback.sql
-- ============================================================================

SET search_path TO public;

-- ----------------------------------------------------------------------------
-- 0. Extensiones opcionales (trigram para el buscador de hallazgos)
-- ----------------------------------------------------------------------------
DO $$
BEGIN
    CREATE EXTENSION IF NOT EXISTS pg_trgm;
EXCEPTION WHEN OTHERS THEN
    RAISE NOTICE 'pg_trgm no disponible; se usara indice btree en el buscador';
END $$;

-- ----------------------------------------------------------------------------
-- 1. STAGING: copia fiel del libro AppSheet
-- ----------------------------------------------------------------------------
CREATE SCHEMA IF NOT EXISTS staging;

COMMENT ON SCHEMA staging IS
    'Copia fiel de los libros AppSheet para auditoria y reproceso. No se transforma.';

CREATE TABLE IF NOT EXISTS staging.appsheet_necropsias_corridas (
    id            bigserial PRIMARY KEY,
    archivo       text        NOT NULL,
    sha256        char(64)    NOT NULL,
    modo          text        NOT NULL,
    filas_leidas  integer     NOT NULL DEFAULT 0,
    inicio        timestamptz NOT NULL DEFAULT now(),
    fin           timestamptz,
    estado        text        NOT NULL DEFAULT 'en_curso'
                  CHECK (estado IN ('en_curso', 'completada', 'fallida'))
);

CREATE TABLE IF NOT EXISTS staging.appsheet_necropsias_filas (
    id          bigserial PRIMARY KEY,
    corrida_id  bigint      NOT NULL
                REFERENCES staging.appsheet_necropsias_corridas(id) ON DELETE CASCADE,
    hoja        text        NOT NULL,
    fila        integer     NOT NULL,
    datos       jsonb       NOT NULL,
    hash        char(64)    NOT NULL,
    cargado_en  timestamptz NOT NULL DEFAULT now(),
    UNIQUE (corrida_id, hoja, fila)
);

CREATE INDEX IF NOT EXISTS idx_staging_filas_hoja
    ON staging.appsheet_necropsias_filas (hoja);
CREATE INDEX IF NOT EXISTS idx_staging_filas_hash
    ON staging.appsheet_necropsias_filas (hash);

COMMENT ON TABLE staging.appsheet_necropsias_filas IS
    'Una fila del Excel por registro, en JSONB, con hash para detectar cambios.';

-- ----------------------------------------------------------------------------
-- 2. CATÁLOGOS
-- ----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS cuidador_aves (
    id         serial PRIMARY KEY,
    codigo     varchar(20) UNIQUE,          -- GVD43
    nombre     varchar(150) NOT NULL,
    galpon     integer,
    activo     boolean NOT NULL DEFAULT true,
    creado_en  timestamptz NOT NULL DEFAULT now()
);

COMMENT ON TABLE cuidador_aves IS
    'Cuidadores de aves del módulo. Independiente de Talento Humano.';

CREATE TABLE IF NOT EXISTS necropsia_causa_muerte (
    id             serial PRIMARY KEY,
    codigo_origen  varchar(40) UNIQUE,      -- Causa_6
    nombre         varchar(120) NOT NULL UNIQUE,
    activo         boolean NOT NULL DEFAULT true
);

CREATE TABLE IF NOT EXISTS necropsia_sistema (
    id      serial PRIMARY KEY,
    codigo  varchar(40)  NOT NULL UNIQUE,
    nombre  varchar(120) NOT NULL,
    orden   smallint     NOT NULL
);

CREATE TABLE IF NOT EXISTS necropsia_hallazgo_catalogo (
    id               serial PRIMARY KEY,
    id_sistema       integer      NOT NULL REFERENCES necropsia_sistema(id) ON DELETE RESTRICT,
    codigo           varchar(40)  NOT NULL,          -- ATRA
    nombre           varchar(160) NOT NULL,          -- Atrapamiento
    nombre_busqueda  text         NOT NULL,          -- atrapamiento (sin tildes)
    col_presencia    text,                           -- Atrapamiento
    col_severidad    text,                           -- Lesión_ATRA
    col_nivel        text,                           -- Nivel_lesion_numerico_ATRA
    orden            smallint     NOT NULL DEFAULT 0,
    activo           boolean      NOT NULL DEFAULT true,
    UNIQUE (id_sistema, codigo),
    UNIQUE (id_sistema, nombre)
);

CREATE INDEX IF NOT EXISTS idx_hallazgo_catalogo_sistema
    ON necropsia_hallazgo_catalogo (id_sistema);

DO $$
BEGIN
    IF EXISTS (SELECT 1 FROM pg_extension WHERE extname = 'pg_trgm') THEN
        EXECUTE 'CREATE INDEX IF NOT EXISTS idx_hallazgo_busqueda_trgm
                 ON necropsia_hallazgo_catalogo USING gin (nombre_busqueda gin_trgm_ops)';
    ELSE
        EXECUTE 'CREATE INDEX IF NOT EXISTS idx_hallazgo_busqueda
                 ON necropsia_hallazgo_catalogo (nombre_busqueda)';
    END IF;
END $$;

CREATE TABLE IF NOT EXISTS archivo (
    id          serial PRIMARY KEY,
    uuid        uuid        NOT NULL UNIQUE DEFAULT gen_random_uuid(),
    sha256      char(64)    NOT NULL UNIQUE,
    mime        varchar(60) NOT NULL,
    bytes       integer     NOT NULL CHECK (bytes > 0),
    ancho       integer,
    alto        integer,
    ruta_orig   text        NOT NULL,
    ruta_web    text,
    ruta_thumb  text,
    creado_en   timestamptz NOT NULL DEFAULT now()
);

COMMENT ON TABLE archivo IS
    'Metadatos de archivos (fotos). Los bytes viven en disco, no en la base.';

-- Reutilización de una tabla existente: solo se agregan columnas opcionales.
ALTER TABLE catalogo_responsables
    ADD COLUMN IF NOT EXISTS cargo  varchar(120),
    ADD COLUMN IF NOT EXISTS activo boolean NOT NULL DEFAULT true;

-- ----------------------------------------------------------------------------
-- 3. HECHOS
-- ----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS necropsia (
    id              serial PRIMARY KEY,
    id_origen       text UNIQUE,            -- Id_Registro de AppSheet
    id_lote         integer NOT NULL REFERENCES cabecera_lotes(id) ON DELETE RESTRICT,
    id_cuidador     integer REFERENCES cuidador_aves(id)        ON DELETE SET NULL,
    id_responsable  integer REFERENCES catalogo_responsables(id) ON DELETE SET NULL,
    fecha           date NOT NULL,
    anamnesis       text,
    toma_muestras   boolean NOT NULL DEFAULT false,
    descripcion     text,
    observaciones   text,
    creado_por      integer REFERENCES usuarios(id) ON DELETE SET NULL,
    creado_en       timestamptz NOT NULL DEFAULT now(),
    actualizado_en  timestamptz NOT NULL DEFAULT now(),
    eliminado_en    timestamptz,
    -- Soporte offline (fase 5)
    id_cliente      uuid UNIQUE,
    dispositivo_id  text,
    origen          varchar(12) NOT NULL DEFAULT 'migracion'
                    CHECK (origen IN ('migracion', 'online', 'offline')),
    version         integer NOT NULL DEFAULT 1
);

CREATE INDEX IF NOT EXISTS idx_necropsia_fecha ON necropsia (fecha);
CREATE INDEX IF NOT EXISTS idx_necropsia_lote  ON necropsia (id_lote);
CREATE INDEX IF NOT EXISTS idx_necropsia_activa
    ON necropsia (fecha) WHERE eliminado_en IS NULL;

COMMENT ON TABLE necropsia IS
    'Cabecera de una necropsia. Semana, día y número de aves se calculan en vw_necropsia.';

CREATE TABLE IF NOT EXISTS necropsia_ave (
    id                  serial PRIMARY KEY,
    id_origen           text UNIQUE,
    id_necropsia        integer NOT NULL REFERENCES necropsia(id) ON DELETE CASCADE,
    numero_ave          integer NOT NULL,
    peso                numeric(10,2),
    condicion           varchar(40),        -- 2-Regular
    condicion_nivel     smallint,           -- 2
    calificacion_calcio varchar(40),
    calcio_nivel        smallint,
    condicion_ave       varchar(80),
    id_causa            integer REFERENCES necropsia_causa_muerte(id) ON DELETE SET NULL,
    descripcion         text,
    duplicado_de        integer REFERENCES necropsia_ave(id) ON DELETE SET NULL,
    creado_en           timestamptz NOT NULL DEFAULT now(),
    id_cliente          uuid UNIQUE,
    CHECK (condicion_nivel IS NULL OR condicion_nivel BETWEEN 1 AND 3),
    CHECK (calcio_nivel    IS NULL OR calcio_nivel    BETWEEN 1 AND 3)
);

CREATE INDEX IF NOT EXISTS idx_ave_necropsia ON necropsia_ave (id_necropsia);
CREATE INDEX IF NOT EXISTS idx_ave_causa     ON necropsia_ave (id_causa);

-- El ave "principal" es única por necropsia; las duplicadas se marcan en duplicado_de.
CREATE UNIQUE INDEX IF NOT EXISTS uq_ave_numero_principal
    ON necropsia_ave (id_necropsia, numero_ave)
    WHERE duplicado_de IS NULL;

CREATE TABLE IF NOT EXISTS necropsia_hallazgo (
    id           serial PRIMARY KEY,
    id_ave       integer NOT NULL REFERENCES necropsia_ave(id) ON DELETE CASCADE,
    id_hallazgo  integer NOT NULL REFERENCES necropsia_hallazgo_catalogo(id) ON DELETE RESTRICT,
    nivel        smallint NOT NULL DEFAULT 0 CHECK (nivel BETWEEN 0 AND 3),
    observacion  text,
    creado_en    timestamptz NOT NULL DEFAULT now(),
    id_cliente   uuid UNIQUE,
    UNIQUE (id_ave, id_hallazgo)
);

CREATE INDEX IF NOT EXISTS idx_hallazgo_ave      ON necropsia_hallazgo (id_ave);
CREATE INDEX IF NOT EXISTS idx_hallazgo_catalogo ON necropsia_hallazgo (id_hallazgo);

CREATE TABLE IF NOT EXISTS necropsia_imagen (
    id           serial PRIMARY KEY,
    id_ave       integer NOT NULL REFERENCES necropsia_ave(id) ON DELETE CASCADE,
    id_sistema   integer REFERENCES necropsia_sistema(id) ON DELETE SET NULL,
    orden        smallint NOT NULL CHECK (orden BETWEEN 1 AND 3),
    id_archivo   integer NOT NULL REFERENCES archivo(id) ON DELETE RESTRICT,
    descripcion  text,
    UNIQUE (id_ave, id_sistema, orden)
);

CREATE INDEX IF NOT EXISTS idx_imagen_ave     ON necropsia_imagen (id_ave);
CREATE INDEX IF NOT EXISTS idx_imagen_archivo ON necropsia_imagen (id_archivo);

-- ----------------------------------------------------------------------------
-- 4. CONTROL DE MIGRACIÓN
-- ----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS migracion_incidencia (
    id          bigserial PRIMARY KEY,
    corrida_id  bigint REFERENCES staging.appsheet_necropsias_corridas(id) ON DELETE SET NULL,
    tipo        text NOT NULL,
    tabla       text,
    id_origen   text,
    detalle     jsonb,
    resuelto    boolean NOT NULL DEFAULT false,
    creado_en   timestamptz NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS idx_incidencia_tipo ON migracion_incidencia (tipo, resuelto);

CREATE TABLE IF NOT EXISTS migracion_conciliacion (
    id             bigserial PRIMARY KEY,
    corrida_id     bigint REFERENCES staging.appsheet_necropsias_corridas(id) ON DELETE SET NULL,
    hoja           text NOT NULL,
    tabla_destino  text NOT NULL,
    filas_origen   integer NOT NULL DEFAULT 0,
    filas_destino  integer NOT NULL DEFAULT 0,
    diferencias    integer NOT NULL DEFAULT 0,
    detalle        jsonb,
    ok             boolean NOT NULL DEFAULT false,
    creado_en      timestamptz NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS idx_conciliacion_hoja ON migracion_conciliacion (hoja);

-- ----------------------------------------------------------------------------
-- 5. VISTAS
-- ----------------------------------------------------------------------------

-- Estado ACTIVO/CONCLUIDO con la misma regla de models/lotes/clasificacion.py
CREATE OR REPLACE VIEW vw_lote_estado AS
SELECT
    c.id,
    c.lote,
    c.fecha_recepcion,
    c.fecha_encasetamiento,
    e.nombre AS empresa,
    c.levante_externo,
    c.estado_manual,
    s.fecha_sem82,
    CASE
        WHEN upper(coalesce(c.estado_manual, '')) = 'CONCLUIDO' THEN 'CONCLUIDO'
        WHEN upper(coalesce(c.estado_manual, '')) = 'ACTIVO'    THEN 'ACTIVO'
        WHEN upper(coalesce(e.nombre, '')) <> 'SAN MARTIN'
            THEN CASE WHEN c.levante_externo THEN 'CONCLUIDO' ELSE 'ACTIVO' END
        WHEN s.fecha_sem82 IS NULL      THEN 'ACTIVO'
        WHEN s.fecha_sem82 <= CURRENT_DATE THEN 'CONCLUIDO'
        ELSE 'ACTIVO'
    END AS estado
FROM cabecera_lotes c
LEFT JOIN empresas e ON e.id = c.empresa_id
LEFT JOIN LATERAL (
    SELECT CASE
             WHEN b.fecha_fin_sem ~ '^\d{4}-\d{2}-\d{2}'
             THEN substring(b.fecha_fin_sem from 1 for 10)::date
           END AS fecha_sem82
    FROM bd_vargas b
    WHERE b.id_lote = c.id
      AND b.sem_prod = 82
    ORDER BY b.id_sem_prod DESC
    LIMIT 1
) s ON true;

COMMENT ON VIEW vw_lote_estado IS
    'Estado ACTIVO/CONCLUIDO con la regla única del módulo de lotes.';

-- Necropsia con edad calculada desde la fecha de recepción (fecha de nacimiento)
CREATE OR REPLACE VIEW vw_necropsia AS
SELECT
    n.id,
    n.id_origen,
    n.fecha,
    n.id_lote,
    l.lote,
    le.estado AS estado_lote,
    l.fecha_recepcion,
    l.fecha_encasetamiento,
    coalesce(l.fecha_recepcion, l.fecha_encasetamiento) AS fecha_base_edad,
    (l.fecha_recepcion IS NOT NULL) AS edad_confiable,
    CASE WHEN coalesce(l.fecha_recepcion, l.fecha_encasetamiento) IS NULL THEN NULL
         ELSE (n.fecha - coalesce(l.fecha_recepcion, l.fecha_encasetamiento)) + 1
    END AS dia,
    CASE WHEN coalesce(l.fecha_recepcion, l.fecha_encasetamiento) IS NULL THEN NULL
         ELSE (n.fecha - coalesce(l.fecha_recepcion, l.fecha_encasetamiento)) / 7
    END AS semana,
    (SELECT count(*) FROM necropsia_ave a WHERE a.id_necropsia = n.id) AS numero_aves,
    n.id_cuidador,
    cu.nombre AS cuidador,
    cu.codigo AS cuidador_codigo,
    n.id_responsable,
    r.nombre AS responsable,
    r.cargo  AS responsable_cargo,
    n.toma_muestras,
    n.anamnesis,
    n.descripcion,
    n.observaciones,
    n.creado_en,
    n.eliminado_en
FROM necropsia n
JOIN cabecera_lotes l ON l.id = n.id_lote
LEFT JOIN vw_lote_estado le ON le.id = l.id
LEFT JOIN cuidador_aves cu ON cu.id = n.id_cuidador
LEFT JOIN catalogo_responsables r ON r.id = n.id_responsable;

-- Causas en formato largo (reemplaza el consolidado ancho)
CREATE OR REPLACE VIEW vw_necropsia_causa_muerte AS
SELECT
    l.lote,
    n.fecha,
    c.nombre AS causa,
    count(*) AS aves
FROM necropsia_ave a
JOIN necropsia n ON n.id = a.id_necropsia
JOIN cabecera_lotes l ON l.id = n.id_lote
JOIN necropsia_causa_muerte c ON c.id = a.id_causa
WHERE n.eliminado_en IS NULL
GROUP BY l.lote, n.fecha, c.nombre;

-- Hallazgos por lote/fecha
CREATE OR REPLACE VIEW vw_necropsia_lesiones AS
SELECT
    l.lote,
    n.fecha,
    s.nombre AS sistema,
    h.nombre AS hallazgo,
    count(*) FILTER (WHERE nh.nivel > 0) AS aves_afectadas,
    round(avg(nh.nivel), 2) AS nivel_promedio
FROM necropsia_hallazgo nh
JOIN necropsia_ave a ON a.id = nh.id_ave
JOIN necropsia n ON n.id = a.id_necropsia
JOIN cabecera_lotes l ON l.id = n.id_lote
JOIN necropsia_hallazgo_catalogo h ON h.id = nh.id_hallazgo
JOIN necropsia_sistema s ON s.id = h.id_sistema
WHERE n.eliminado_en IS NULL
GROUP BY l.lote, n.fecha, s.nombre, h.nombre;

-- Condición y pesos por lote/fecha
CREATE OR REPLACE VIEW vw_necropsia_condicion AS
SELECT
    l.lote,
    n.fecha,
    count(*) AS aves,
    count(*) FILTER (WHERE a.condicion_nivel = 1) AS cond_bajo,
    count(*) FILTER (WHERE a.condicion_nivel = 2) AS cond_regular,
    count(*) FILTER (WHERE a.condicion_nivel = 3) AS cond_alto,
    count(*) FILTER (WHERE a.calcio_nivel = 1) AS calcio_bajo,
    count(*) FILTER (WHERE a.calcio_nivel = 2) AS calcio_regular,
    count(*) FILTER (WHERE a.calcio_nivel = 3) AS calcio_alto,
    round(avg(a.peso), 1) AS peso_promedio,
    min(a.peso) AS peso_min,
    max(a.peso) AS peso_max
FROM necropsia_ave a
JOIN necropsia n ON n.id = a.id_necropsia
JOIN cabecera_lotes l ON l.id = n.id_lote
WHERE n.eliminado_en IS NULL
GROUP BY l.lote, n.fecha;

-- Cruce con la mortalidad diaria oficial (reporte_diario)
CREATE OR REPLACE VIEW vw_necropsia_mortalidad_lote AS
SELECT
    l.id  AS id_lote,
    l.lote,
    le.estado AS estado_lote,
    x.necropsias,
    x.aves_analizadas,
    x.ultima_necropsia,
    m.muertas,
    m.ultima_mortalidad
FROM cabecera_lotes l
LEFT JOIN vw_lote_estado le ON le.id = l.id
LEFT JOIN LATERAL (
    SELECT
        count(DISTINCT n.id) AS necropsias,
        count(a.id)          AS aves_analizadas,
        max(n.fecha)         AS ultima_necropsia
    FROM necropsia n
    LEFT JOIN necropsia_ave a ON a.id_necropsia = n.id
    WHERE n.id_lote = l.id AND n.eliminado_en IS NULL
) x ON true
LEFT JOIN LATERAL (
    SELECT sum(r.muertas) AS muertas, max(r.fecha) AS ultima_mortalidad
    FROM reporte_diario r
    WHERE r.id_lote = l.id
) m ON true
WHERE coalesce(x.necropsias, 0) > 0;

COMMENT ON VIEW vw_necropsia_mortalidad_lote IS
    'Necropsias y aves analizadas por lote, junto a la mortalidad diaria de reporte_diario.';

-- ----------------------------------------------------------------------------
-- 6. COMENTARIOS DE COLUMNAS CLAVE
-- ----------------------------------------------------------------------------
COMMENT ON COLUMN necropsia.id_lote        IS 'FK a cabecera_lotes. El lote nunca se duplica.';
COMMENT ON COLUMN necropsia.id_cliente     IS 'UUID generado en la tablet; idempotencia de sincronización.';
COMMENT ON COLUMN necropsia_ave.duplicado_de IS 'Si no es NULL, esta ave es duplicada de otra y no compite por el número.';
COMMENT ON COLUMN necropsia_hallazgo.nivel IS '0 = presente sin graduar; 1..3 equivalen a +, ++, +++.';
COMMENT ON COLUMN archivo.sha256           IS 'Hash del contenido: evita guardar la misma foto dos veces.';
